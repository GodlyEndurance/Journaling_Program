'''
e2e.py

Facade pattern
End-to-end operations for the journaling program. e2e owns orchestration
across the Journaling subsystem (StorageManager/PageManager/ItemActionHistory)
and the Security subsystem (EncryptionManager), so main.py (and its argparse
CLI) never has to know about either subsystem directly -- it only calls
methods on e2e.
'''
import os
import sys
import getpass
from datetime import datetime

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_JOURNALING_DIR = os.path.join(_BACKEND_DIR, "Journaling")
_SECURITY_DIR = os.path.join(_BACKEND_DIR, "Security")
for _dir in (_JOURNALING_DIR, _SECURITY_DIR):
    if _dir not in sys.path:
        sys.path.insert(0, _dir)

import config
from StorageManager import StorageManager
from PageManager import PageManager
from ItemActionHistory import ItemActionHistory
from StorageNode import File, Folder, EntryType
from Item import Item
from Sorter import SortMetric

from EncryptionManager import EncryptionManager
from Database import (JournalEntryDatabaseAdapter, KeyRecordDatabaseAdapter,
                       StorageFolderDatabaseAdapter, UserDatabaseAdapter)
from EncryptedFile import EncryptedFile
from User import User


# CLI-friendly string -> enum lookups, so main.py's argparse can use plain
# strings (choices=[...]) instead of importing these enums itself.
ENTRY_TYPES = {"D": EntryType.D, "W": EntryType.W, "M": EntryType.M, "Y": EntryType.Y}
SORT_METRICS = {
    "filename": SortMetric.Filename,
    "datemodified": SortMetric.DateModified,
    "favorite": SortMetric.Favorite,
}


def _pgConnectionString(database: str) -> str:
    # Matches backend/Database/docker-compose.yml's env vars and defaults
    # (see backend/Database/.env.example) -- one Postgres instance, one
    # database per DatabaseAdapter subclass.
    user = os.environ.get("POSTGRES_USER", "postgres")
    password = os.environ.get("POSTGRES_PASSWORD", "changeme")
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def _nowString() -> str:
    # "Date modified" includes hour:minute (not just the date) -- used for
    # create_page/add_item/edit_item/delete_item, never settable by the caller.
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _nowTimestampString() -> str:
    # Item.timestamp -- a human-readable "when was this item added" marker
    # (unlike _nowString(), includes seconds, so items added within the same
    # minute still get distinguishable timestamps).
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _nextItemID(file) -> int:
    # Items are never re-numbered/reused -- the next id continues from
    # whatever the highest existing id in this file's ItemList already is
    # (works the same whether that list came from this process's own
    # earlier add_item calls, or was just reconstructed from a decrypt).
    existingIDs = [item.get_id() for item in file.ItemList if item.get_id() is not None]
    return max(existingIDs, default=0) + 1


class e2e():
    def __init__(self, username: str, email: str):
        if (config.TEST_MODE): print(f"\n====== e2e.__init__ ======")

        self.aH = ItemActionHistory()
        self.sM = StorageManager()
        self.pM = PageManager(self.aH, self.sM)

        journalDBAdapter = JournalEntryDatabaseAdapter(_pgConnectionString("indexDB"))
        keyRecordDBAdapter = KeyRecordDatabaseAdapter(_pgConnectionString("keyrecord_db"))
        self.eM = EncryptionManager(journalDBAdapter, keyRecordDBAdapter)
        # Kept directly (not just reachable via self.eM.journalDBAdapter) so
        # list_entries() can query the DB without reaching into eM's internals.
        self.journalDBAdapter = journalDBAdapter
        self.storageFolderDBAdapter = StorageFolderDatabaseAdapter(_pgConnectionString("indexDB"))
        self.userDBAdapter = UserDatabaseAdapter(_pgConnectionString("user_db"))

        self.user = User(username, email)

        # user_db round-trip: load this user's persisted preferences (just
        # encryptChoice, for now) if they've been seen before; otherwise
        # this is a brand-new user, so persist a fresh row (encryptChoice
        # defaults to True on both User() and the users table).
        existingUser = self.userDBAdapter.get(username)
        if existingUser is not None:
            self.user.setEncryptChoice(existingUser.getEncryptChoice())
        else:
            self.userDBAdapter.add(username, email, self.user.getEncryptChoice())

        # sM starts out as a fresh, empty-of-files skeleton every process --
        # replace/populate it here with whatever this user already has
        # persisted (storage_folders + index_entries), so e.g. decrypt
        # works without needing an `encrypt` earlier in this same process.
        self._hydrateStorageTree(username)

        if (config.TEST_MODE): print(f"====== End e2e.__init__ ======\n")

    # PRIVATE - loads (or, on a user's first run, persists) the folder tree

    def _hydrateStorageTree(self, username: str):
        existingFolders = self.storageFolderDBAdapter.getAll(username)
        if not existingFolders:
            # First time for this user: persist the fresh skeleton
            # StorageManager just built in-memory (Root/Continuity/
            # Favorites/Series/Volumes/Chapters/Pages), assigning folderIDs
            # top-down so each child's parent_id is already known.
            self._persistFolderRecursive(self.sM.root, username)
        else:
            # Reconstruct parent/child links among the loaded folders (each
            # a fresh, unlinked object straight out of the DB).
            byID = {folder.getFolderID(): folder for folder in existingFolders}
            for folder in existingFolders:
                parentID = folder.getParentFolderID()
                if parentID is not None and parentID in byID:
                    byID[parentID].Add(folder)

            root = next((f for f in existingFolders if f.getParentFolderID() is None), None)
            if root is None:
                raise RuntimeError(f"No root folder found in storage_folders for user {username!r}")

            def childByName(folder, name):
                return next((c for c in folder.children if isinstance(c, Folder) and c.getName() == name), None)

            # Re-point sM's named attributes at the loaded objects --
            # StorageManager's business-rule checks compare against these
            # specific instances (e.g. `if folder == self.subroot`), so the
            # loaded tree must replace the fresh skeleton, not sit beside it.
            self.sM.root = root
            subroot = childByName(root, "Continuity")
            subroot1 = childByName(root, "Favorites")
            if subroot is not None:
                self.sM.subroot = subroot
                self.sM.entryRootY = childByName(subroot, "Series") or self.sM.entryRootY
                self.sM.entryRootM = childByName(subroot, "Volumes") or self.sM.entryRootM
                self.sM.entryRootW = childByName(subroot, "Chapters") or self.sM.entryRootW
                self.sM.entryRootD = childByName(subroot, "Pages") or self.sM.entryRootD
            if subroot1 is not None:
                self.sM.subroot1 = subroot1

        # Place every persisted encrypted file under its folder (by
        # folderID) -- done the same way regardless of which branch above
        # ran, so a user's first hydration doesn't miss pre-existing entries.
        byFolderID = {}
        def indexFolders(folder):
            if folder.getFolderID() is not None:
                byFolderID[folder.getFolderID()] = folder
            for child in folder.children:
                if isinstance(child, Folder):
                    indexFolders(child)
        indexFolders(self.sM.root)

        for entry in self.journalDBAdapter.getAll(username):
            parentFolder = byFolderID.get(entry.getParentFolderID(), self.sM.root)
            parentFolder.Add(entry)
            if entry.getFavorite():
                # Mirrors StorageManager.ToggleFavorite exactly: Favorites
                # holds a SECOND reference to the same file object, not a
                # reparenting -- appending directly (not via Add(), which
                # would incorrectly move it out of its real folder).
                self.sM.subroot1.children.append(entry)

    def _persistFolderRecursive(self, folder: Folder, username: str, parentPath: str = None):
        # folder_id is a natural key (the folder's own path, not a surrogate
        # UUID -- see 05-storage-folders-schema.sql) -- compute and set it
        # here, before persisting, since StorageFolderDatabaseAdapter.add()
        # no longer generates one.
        folderPath = f"{parentPath}/{folder.getName()}" if parentPath else folder.getName()
        folder.setFolderID(folderPath)
        folder.setParentFolderID(parentPath)
        self.storageFolderDBAdapter.add(folder, username)
        for child in folder.children:
            if isinstance(child, Folder):
                self._persistFolderRecursive(child, username, parentPath=folderPath)

    # PRIVATE - CLI glue helpers (sM/pM have no name-based lookup of their own)

    # Whole-tree search by plain name -- works unambiguously for every
    # singleton-named folder (Root/Continuity/Favorites/Series/Volumes/
    # Chapters/Pages) and any custom folder whose name happens to be unique
    # tree-wide. Ambiguous cases (two folders sharing a name under different
    # parents) need _resolveFolder's path syntax instead.
    def _findFolder(self, name: str) -> Folder:
        def search(folder: Folder):
            if folder.getName() == name:
                return folder
            for child in folder.children:
                if isinstance(child, Folder):
                    found = search(child)
                    if found is not None:
                        return found
            return None
        found = search(self.sM.root)
        if found is None:
            raise ValueError(f"No folder named {name!r} found")
        return found

    # Accepts either a plain folder name (delegates to _findFolder) or a
    # "/"-separated path (e.g. "Root/MyFolder/SubFolder", or "MyFolder/Sub"
    # with the leading "Root" omitted) -- walked segment by segment from
    # the root. Used everywhere a target/containing folder is identified.
    def _resolveFolder(self, pathOrName: str) -> Folder:
        if "/" not in pathOrName:
            return self._findFolder(pathOrName)

        segments = pathOrName.split("/")
        node = self.sM.root
        if segments[0] == self.sM.root.getName():
            segments = segments[1:]
        for segment in segments:
            match = next((c for c in node.children if isinstance(c, Folder) and c.getName() == segment), None)
            if match is None:
                raise ValueError(f"No folder found at path {pathOrName!r} (no subfolder named {segment!r} in {node.getName()!r})")
            node = match
        return node

    # Maps an --entry-type letter to the corresponding fixed entry-root
    # folder (D -> Pages, W -> Chapters, M -> Volumes, Y -> Series).
    def _entryRootForType(self, entryType: str) -> Folder:
        mapping = {"D": self.sM.entryRootD, "W": self.sM.entryRootW,
                   "M": self.sM.entryRootM, "Y": self.sM.entryRootY}
        if entryType not in mapping:
            raise ValueError(f"Invalid entry type {entryType!r}; must be one of {sorted(mapping.keys())}")
        return mapping[entryType]

    # Resolves a file via exactly ONE of three addressing modes:
    #   (A) entryType + entryNum + name -- a file inside Series/Volumes/Chapters/Pages
    #   (B) favorite=True + name -- a file inside Favorites (names are unique there -- see toggle_favorite)
    #   (C) path -- the full "/"-separated path to the file, for anything else
    # Used by every command that references a single file (display-file,
    # encrypt, decrypt, move, rename, delete, toggle-favorite, duplicate-file,
    # add-item, edit-item, delete-item).
    def _resolveFile(self, entryType: str = None, entryNum: int = None, name: str = None,
                      favorite: bool = False, path: str = None) -> File:
        suppliedModes = []
        if entryType is not None or entryNum is not None:
            suppliedModes.append("entry")
        if favorite:
            suppliedModes.append("favorite")
        if path is not None:
            suppliedModes.append("path")

        if len(suppliedModes) != 1:
            raise ValueError(
                "Specify exactly one way to identify the file: "
                "(A) --entry-type together with --entry-num and/or --name, for a file inside Series/Volumes/Chapters/Pages; "
                "(B) --favorite and --name together, for a file inside Favorites; or "
                "(C) --path and --name together, for anywhere else."
            )

        mode = suppliedModes[0]

        if mode == "entry":
            if entryType is None:
                raise ValueError("Mode (A) requires --entry-type (plus --entry-num and/or --name).")
            if entryNum is None and name is None:
                raise ValueError("Mode (A) requires --entry-type together with --entry-num and/or --name "
                                  "(at least one of the two -- a file's name alone isn't enough to tell which "
                                  "entry-type folder it's in, since e.g. Pages and Chapters can share a date).")
            folder = self._entryRootForType(entryType)
            candidates = [c for c in folder.children if isinstance(c, File)
                          and (entryNum is None or c.getEntryNum() == entryNum)
                          and (name is None or c.getName() == name)]
            if not candidates:
                raise ValueError(f"No file found in {folder.getName()!r} matching entry-num={entryNum!r}, name={name!r}")
            if len(candidates) > 1:
                raise ValueError(f"Multiple files found in {folder.getName()!r} matching entry-num={entryNum!r}, "
                                  f"name={name!r} -- provide both --entry-num and --name to disambiguate")
            return candidates[0]

        if mode == "favorite":
            if name is None:
                raise ValueError("Mode (B) requires --name together with --favorite.")
            match = next((c for c in self.sM.subroot1.children if isinstance(c, File) and c.getName() == name), None)
            if match is None:
                raise ValueError(f"No favorited file named {name!r} found")
            return match

        # mode == "path"
        # --path is the containing FOLDER only (folder names never contain
        # "/", so splitting on it is unambiguous there) -- --name is the
        # filename, compared by exact string equality rather than further
        # split, so it can safely contain "/" itself (e.g. date-style names
        # like "11/01/2026", which would otherwise collide with --path's
        # own folder-hierarchy separator).
        if name is None:
            raise ValueError("Mode (C) requires --name (the filename) together with --path (the containing folder).")
        folder = self._resolveFolder(path)
        match = next((c for c in folder.children if isinstance(c, File) and c.getName() == name), None)
        if match is None:
            raise ValueError(f"No file named {name!r} found in folder at path {path!r}")
        return match

    def _promptPassphrase(self, prompt: str, passphrase: str = None) -> str:
        # Allows scripting via --passphrase, but defaults to a hidden
        # interactive prompt so passphrases don't land in shell history.
        return passphrase if passphrase is not None else getpass.getpass(prompt)

    def _promptEmailCode(self, emailCode: str = None) -> str:
        # Allows scripting via --email-code, but defaults to an interactive
        # prompt -- run send_email_verification_code first to receive one.
        return emailCode if emailCode is not None else input("Email verification code: ")

    # Encrypt/Decrypt/generateEncryptKey/generateRecoveryCode all read
    # user.getPrivateKey() internally (see EncryptionManager.py/KeyManager.py)
    # -- unlike knowResetPrivateKey, which takes the current passphrase as an
    # explicit argument instead (recoverResetPrivateKey/Reprovision need no
    # passphrase at all -- a fresh one is generated and returned to the user).
    # Lazily prompts/sets it once per session, only when one of those is actually used.
    def _ensurePassphrase(self, passphrase: str = None):
        if passphrase is not None:
            self.user.setPrivateKey(passphrase)
        elif not self.user.getPrivateKey():
            self.user.setPrivateKey(getpass.getpass("Passphrase: "))

    # ===================== Filesystem structuring and management: sM =====================
    # All of sM's functions

    def display_all(self, metric: str):
        self.sM.DisplayAll(SORT_METRICS[metric])

    def display_folder(self, folderName: str, metric: str):
        self.sM.DisplayFolder(self._resolveFolder(folderName), SORT_METRICS[metric])

    def display_file(self, entryType: str = None, entryNum: int = None, name: str = None,
                      favorite: bool = False, path: str = None):
        self.sM.DisplayFile(self._resolveFile(entryType, entryNum, name, favorite, path))

    def add_folder(self, name: str, targetFolderName: str):
        targetFolder = self._resolveFolder(targetFolderName)
        # Checked proactively (not just left to the DB's unique constraint)
        # so a refused add is also refused in sM's in-memory tree -- keeps
        # the two in sync instead of ending up with a folder that "exists"
        # in memory for this process but failed to ever reach the DB.
        if any(isinstance(c, Folder) and c.getName() == name for c in targetFolder.children):
            raise ValueError(f"A folder named {name!r} already exists in {targetFolderName!r}")

        folder = Folder()
        folder.setName(name)
        self.sM.Add(folder, targetFolder)
        if folder in targetFolder.children:  # Add() silently no-ops if the target folder refuses this child (e.g. Favorites)
            parentPath = targetFolder.getFolderID()
            folder.setFolderID(f"{parentPath}/{name}" if parentPath else name)
            folder.setParentFolderID(parentPath)
            self.storageFolderDBAdapter.add(folder, self.user.getUsername())
        return folder

    # Targets EITHER a folder (via folderName -- a plain name or "/" path,
    # see _resolveFolder) OR a file (via the entryType/entryNum/name/
    # favorite/path addressing modes, see _resolveFile) -- exactly one of
    # the two must be specified; never both, never neither.
    def _resolveNode(self, folderName: str = None, entryType: str = None, entryNum: int = None,
                      name: str = None, favorite: bool = False, path: str = None):
        fileModeGiven = entryType is not None or entryNum is not None or favorite or path is not None
        folderModeGiven = folderName is not None
        if fileModeGiven and folderModeGiven:
            raise ValueError("Specify either --folder (to target a folder) or the file-identification options (not both).")
        if not fileModeGiven and not folderModeGiven:
            raise ValueError("Specify --folder to target a folder, or one of the file-identification modes to target a file.")
        if folderModeGiven:
            return self._resolveFolder(folderName)
        return self._resolveFile(entryType, entryNum, name, favorite, path)

    def rename(self, newName: str, folderName: str = None, entryType: str = None, entryNum: int = None,
               name: str = None, favorite: bool = False, path: str = None):
        node = self._resolveNode(folderName, entryType, entryNum, name, favorite, path)
        if isinstance(node, Folder) and node.getFolderID() is not None:
            oldFolderID = node.getFolderID()
            self.sM.Rename(node, newName)
            # folder_id/entry_id are natural keys built from the node's own
            # name (see 05-storage-folders-schema.sql) -- renaming changes
            # the folder's own path, which cascades into every descendant's
            # path too (they all embed this folder's old path as a prefix).
            self._renameFolderPathRecursive(node, oldFolderID)
        elif isinstance(node, File) and node.getEntryID() is not None:
            oldEntryID = node.getEntryID()
            self.sM.Rename(node, newName)
            parentPath = node.getParentFolderID()
            node.setEntryID(f"{parentPath}/{newName}" if parentPath else newName)
            self.journalDBAdapter.rename(self.user.getUsername(), oldEntryID, node)
        else:
            self.sM.Rename(node, newName)  # not yet persisted -- nothing to update in the DB

    # PRIVATE - recomputes and persists this folder's own folder_id (and,
    # recursively, every descendant folder's/file's folder_id/entry_id) after
    # a rename -- the DB's ON UPDATE CASCADE only fixes direct children's
    # parent_folder_id FK pointer, not the text content of their own paths.
    def _renameFolderPathRecursive(self, folder: Folder, oldFolderID: str):
        parentPath = folder.getParentFolderID()
        newFolderID = f"{parentPath}/{folder.getName()}" if parentPath else folder.getName()
        folder.setFolderID(newFolderID)
        self.storageFolderDBAdapter.rename(self.user.getUsername(), oldFolderID, folder)
        for child in folder.children:
            if isinstance(child, Folder) and child.getFolderID() is not None:
                oldChildFolderID = child.getFolderID()
                child.setParentFolderID(newFolderID)
                self._renameFolderPathRecursive(child, oldChildFolderID)
            elif isinstance(child, File) and child.getEntryID() is not None:
                oldChildEntryID = child.getEntryID()
                child.setParentFolderID(newFolderID)
                child.setEntryID(f"{newFolderID}/{child.getName()}")
                self.journalDBAdapter.rename(self.user.getUsername(), oldChildEntryID, child)

    def move(self, targetFolderName: str, entryType: str = None, entryNum: int = None, name: str = None,
             favorite: bool = False, path: str = None):
        node = self._resolveFile(entryType, entryNum, name, favorite, path)
        targetFolder = self._resolveFolder(targetFolderName)
        resultNode = self.sM.Move(node, targetFolder)

        if resultNode is node:
            # A genuine move happened -- persist the parent/entryID change
            # on the original.
            if isinstance(node, File) and node.getEntryID() is not None:
                oldEntryID = node.getEntryID()
                newParentPath = targetFolder.getFolderID()
                node.setParentFolderID(newParentPath)
                node.setEntryID(f"{newParentPath}/{node.getName()}" if newParentPath else node.getName())
                self.journalDBAdapter.rename(self.user.getUsername(), oldEntryID, node)
        elif resultNode is not None:
            # Move() instead duplicated `node` and placed the duplicate in
            # targetFolder (source was in Favorites or one of Continuity's
            # Y/M/W/D entry folders -- the original never actually leaves).
            # Persist the duplicate as its own, independent entry.
            if isinstance(node, EncryptedFile):
                # Same limitation as duplicate_file(): deepCopy() only
                # carries plaintext File fields, so an already-encrypted
                # source's duplicate has no real content to persist here.
                pass
            else:
                resultNode.setUsername(self.user.getUsername())
                parentPath = targetFolder.getFolderID()
                resultNode.setEntryID(f"{parentPath}/{resultNode.getName()}" if parentPath else resultNode.getName())
                resultNode.setParentFolderID(parentPath)
                self.journalDBAdapter.add(resultNode)

        # (resultNode, wasDuplicated) -- lets the caller report accurately
        # whether the original actually moved, or stayed put and a
        # duplicate was placed in targetFolder instead.
        return resultNode if resultNode is not None else node, resultNode is not None and resultNode is not node

    def delete(self, folderName: str = None, entryType: str = None, entryNum: int = None,
               name: str = None, favorite: bool = False, path: str = None):
        node = self._resolveNode(folderName, entryType, entryNum, name, favorite, path)
        protectedRoots = (self.sM.root, self.sM.subroot, self.sM.subroot1)
        protectedEntryFolders = (self.sM.entryRootY, self.sM.entryRootM, self.sM.entryRootW, self.sM.entryRootD)
        # StorageManager.Delete already refuses these, but only announces it
        # via a TEST_MODE-gated print (silent no-op otherwise) -- check here
        # first instead, so the caller actually finds out it didn't happen.
        if node in protectedRoots:
            raise ValueError(f"Cannot delete {node.getName()!r}: it is a protected folder (Root/Continuity/Favorites).")
        if node in protectedEntryFolders:
            raise ValueError(f"Cannot delete {node.getName()!r}: it is a protected entry folder "
                              "(Series/Volumes/Chapters/Pages) inside Continuity.")

        self.sM.Delete(node)
        if isinstance(node, Folder) and node.getFolderID() is not None:
            self.storageFolderDBAdapter.delete(self.user.getUsername(), node.getFolderID())
        elif isinstance(node, File) and node.getEntryID() is not None:
            self.journalDBAdapter.delete(self.user.getUsername(), node.getEntryID())

    def toggle_favorite(self, entryType: str = None, entryNum: int = None, name: str = None,
                         favorite: bool = False, path: str = None):
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        # Adding (not removing) -- ToggleFavorite shares the SAME file object
        # reference into Favorites' children rather than reparenting it, so
        # two different real files could otherwise end up displaying the
        # exact same name inside Favorites. Per design: refuse rather than
        # silently auto-rename (that would also rename the file everywhere
        # else, since it's one shared object/DB row).
        if not file.getFavorite():
            collision = next((c for c in self.sM.subroot1.children
                               if isinstance(c, File) and c.getName() == file.getName() and c is not file), None)
            if collision is not None:
                raise ValueError(f"Cannot favorite {file.getName()!r}: a different file with that name is "
                                  "already in Favorites. Rename one of them first.")
        self.sM.ToggleFavorite(file)
        self._persistNodeIfPersisted(file)
        return file

    def duplicate_file(self, entryType: str = None, entryNum: int = None,
                        name: str = None, favorite: bool = False, path: str = None):
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        # Duplicate always lands right next to the source -- in the SAME
        # folder it's already in -- not some other folder of your choosing
        # (that's what move/encrypt-into-a-different-folder are for).
        targetFolder = file.getParent()

        # "No duplicate files allowed" in the Continuity subtree (Series/
        # Volumes/Chapters/Pages -- see StorageManager.__init__'s comment;
        # Favorites explicitly allows duplicates instead) -- with no
        # --target to redirect the duplicate elsewhere anymore, the only
        # possible destination for a Continuity-subtree file would always
        # violate that rule, so refuse outright instead.
        protectedEntryFolders = (self.sM.entryRootY, self.sM.entryRootM, self.sM.entryRootW, self.sM.entryRootD)
        if targetFolder in protectedEntryFolders or targetFolder is self.sM.subroot:
            raise ValueError(f"Cannot duplicate {file.getName()!r}: duplicate files are not allowed inside "
                              "the Continuity folder (Series/Volumes/Chapters/Pages). Move it to Favorites "
                              "or another folder first if you need a duplicate.")

        self.sM.DuplicateFile(file, targetFolder)
        duplicate = targetFolder.children[-1]  # DuplicateFile just Add()-ed it, which always appends

        if isinstance(file, EncryptedFile):
            # NOTE: duplicating an already-encrypted file is not persisted --
            # deepCopy() (StorageNode.py) only copies plaintext File fields
            # (and EncryptedFile.getData() is always "" -- real content
            # lives only in cyphertext), so the duplicate would need
            # re-encrypting to get real ciphertext of its own; out of scope
            # for now, so this stays in-memory-only.
            pass
        else:
            # Source was a persisted, unencrypted file -- its real content
            # (and item markers, though NOT ItemList itself -- deepCopy()
            # deliberately doesn't copy that, see
            # test_FileDeepCopy_DoesNotCopyItemList) carried over via
            # deepCopy(), so persist the duplicate too, under its own
            # distinct entryID (remakeDuplicateName may have renamed it to
            # avoid a collision in targetFolder).
            duplicate.setUsername(self.user.getUsername())
            parentPath = targetFolder.getFolderID()
            duplicate.setEntryID(f"{parentPath}/{duplicate.getName()}" if parentPath else duplicate.getName())
            duplicate.setParentFolderID(parentPath)
            self.journalDBAdapter.add(duplicate)
        return duplicate

    # PRIVATE - persists a non-key change (e.g. favorite status) for
    # whichever DB-backed node type this is (Folder -> storage_folders,
    # EncryptedFile -> index_entries); a no-op for plaintext Files/Folders
    # with no DB row yet. NOT used for renames -- those change the node's own
    # ID (see rename()/_renameFolderPathRecursive()), which this doesn't handle.
    def _persistNodeIfPersisted(self, node):
        if isinstance(node, Folder) and node.getFolderID() is not None:
            self.storageFolderDBAdapter.update(node, self.user.getUsername())
        elif isinstance(node, File) and node.getEntryID() is not None:
            self.journalDBAdapter.update(node)

    # ===================== File (page) creation and management: pM =====================
    # All of pM's functions
    # Some of pM's functions will use sM's functions

    def undo(self):
        self.pM.Undo()

    def create_page(self, name: str, entryType: str, entryNum: int):
        file = File()
        file.setName(name)
        file.setEntryType(ENTRY_TYPES[entryType])
        file.setEntryNum(entryNum)
        file.setDateModified(_nowString())  # always "now" -- not something the caller can set/override
        # Content comes entirely from items (add-item) -- see
        # File.syncDataFromItems -- so a freshly created page starts empty.
        file.setData("")
        # --entry-type already fully determines the containing folder
        # (D/W/M/Y -> Pages/Chapters/Volumes/Series), so no separate
        # --target is needed here (unlike add-folder/move/duplicate-file,
        # which can target any arbitrary folder).
        folder = self._entryRootForType(entryType)
        self.pM.CreatePage(file, folder)
        # CreatePage silently no-ops on a duplicate name -- file.getParent()
        # stays None in that case, since it was never actually linked into
        # the tree; only persist a page that was actually created.
        if file.getParent() is not None:
            file.setUsername(self.user.getUsername())
            parentPath = folder.getFolderID()
            file.setEntryID(f"{parentPath}/{name}" if parentPath else name)
            file.setParentFolderID(parentPath)
            self.journalDBAdapter.add(file)
        return file

    # PRIVATE - guards add_item/edit_item/delete_item against an already-
    # encrypted node: its ItemList only has id/position/timestamp metadata
    # (no content -- see Database.py's item_list column), so mutating it
    # directly here would silently produce bogus, content-less `data` the
    # next time it's displayed -- decrypt first (which rebuilds ItemList
    # with real content from the correctly-stored cyphertext), make the
    # edit on that returned File, then encrypt it again.
    def _requireUnencrypted(self, file):
        if isinstance(file, EncryptedFile):
            raise ValueError(f"{file.getName()!r} is already encrypted -- decrypt it first, edit the decrypted "
                              "copy's items, then encrypt again. Editing items directly on an encrypted file "
                              "is not supported (its item content isn't available until decrypted).")

    def add_item(self, content: str, entryType: str = None, entryNum: int = None, name: str = None,
                 favorite: bool = False, path: str = None):
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        self._requireUnencrypted(file)
        item = Item(content)
        item.set_id(_nextItemID(file))
        item.set_timestamp(_nowTimestampString())
        self.pM.AddItem(file, item)
        file.syncDataFromItems()  # recomputes positions + data (now item-derived) to include this new item
        file.setDateModified(_nowString())
        if file.getEntryID() is not None:  # always true in practice -- create_page persists immediately now
            self.journalDBAdapter.update(file)
        return item

    def edit_item(self, position: int, newText: str, entryType: str = None, entryNum: int = None,
                  name: str = None, favorite: bool = False, path: str = None):
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        self._requireUnencrypted(file)
        item = file.ItemList[position]
        self.pM.EditItem(file, item, newText)
        file.syncDataFromItems()  # data must reflect this item's new content
        file.setDateModified(_nowString())
        if file.getEntryID() is not None:
            self.journalDBAdapter.update(file)

    def delete_item(self, position: int, entryType: str = None, entryNum: int = None, name: str = None,
                     favorite: bool = False, path: str = None):
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        self._requireUnencrypted(file)
        item = file.ItemList[position]
        self.pM.DeleteItem(file, item, position)
        file.syncDataFromItems()  # reindexes remaining items' positions + drops the deleted item from data
        file.setDateModified(_nowString())
        if file.getEntryID() is not None:
            self.journalDBAdapter.update(file)

    # ===================== Extending Filesystem (for files) with encryption: eM =====================
    # All of eM's functions

    # A convenience, DB-direct view (no decryption needed, since name/
    # entryType/entryNum are plaintext) -- display_all/display_folder now
    # show the same persisted entries too, via _hydrateStorageTree.
    def list_entries(self):
        entries = self.journalDBAdapter.getAll(self.user.getUsername())
        print(f"\n{len(entries)} journal entr{'y' if len(entries) == 1 else 'ies'} in indexDB for user {self.user.getUsername()!r}:")
        for entry in entries:
            print(f"  entryID={entry.getEntryID()}: {entry!r}")
        return entries

    def encrypt(self, entryType: str = None, entryNum: int = None, name: str = None, favorite: bool = False,
                path: str = None, passphrase: str = None):
        if not self.user.getEncryptChoice():
            raise ValueError("Encryption is disabled for this user (encrypt_choice is off) -- "
                              "run set-encrypt-choice --on first.")
        self._ensurePassphrase(passphrase)
        file = self._resolveFile(entryType, entryNum, name, favorite, path)
        folder = file.getParent()
        # parentFolderID lets Encrypt() compute/persist entryID (a natural
        # key -- "<folder path>/<name>", not a surrogate UUID) itself, in
        # one shot, rather than inserting then following up with an update().
        encryptedFile = self.eM.Encrypt(file, self.user, parentFolderID=folder.getFolderID())

        # kM.encryptFile builds a brand-new EncryptedFile with no parent
        # reference, so the tree placement has to be redone here: swap the
        # plaintext File node for the persisted EncryptedFile.
        folder.children.remove(file)
        folder.Add(encryptedFile)

        return encryptedFile

    def decrypt(self, entryType: str = None, entryNum: int = None, name: str = None, favorite: bool = False,
                path: str = None, passphrase: str = None, unlock: bool = False) -> File:
        self._ensurePassphrase(passphrase)
        encryptedFile = self._resolveFile(entryType, entryNum, name, favorite, path)
        if not isinstance(encryptedFile, EncryptedFile):
            raise ValueError(f"File {encryptedFile.getName()!r} exists but has not been encrypted yet; run `encrypt` first")
        decryptedFile = self.eM.Decrypt(encryptedFile, self.user)

        # Unlock (persist back to plaintext_data + swap the tree node) when
        # EITHER this user's global encrypt_choice is off, OR the caller
        # explicitly asked to unlock just this one entry via --unlock --
        # the latter lets a single file be edited without bulk-reverting
        # every other encrypted entry this user has (unlike flipping
        # encrypt_choice off, which is global -- see set_encrypt_choice).
        if not self.user.getEncryptChoice() or unlock:
            # persist the decrypted content back to plaintext_data (clearing
            # cyphertext/key_version -- see JournalEntryDatabaseAdapter.update,
            # which writes whichever column set matches the object's type),
            # and swap the tree node to the plain, now-editable File so
            # add-item/edit-item/delete-item work on it directly without
            # needing to decrypt again.
            folder = encryptedFile.getParent()
            folder.children.remove(encryptedFile)
            folder.Add(decryptedFile)
            self.journalDBAdapter.update(decryptedFile)

        return decryptedFile

    # PRIVATE - walks the whole tree for EncryptedFile nodes belonging to
    # this user, decrypting and persisting each back to plaintext_data.
    # Used by set_encrypt_choice when turning encryption off: "disabled"
    # means nothing should remain encrypted in the DB afterward.
    def _revertAllEncryptedEntriesToPlaintext(self) -> int:
        def collectEncryptedFiles(folder):
            found = []
            for child in list(folder.children):
                if isinstance(child, EncryptedFile):
                    found.append((folder, child))
                elif isinstance(child, Folder):
                    found.extend(collectEncryptedFiles(child))
            return found

        matches = collectEncryptedFiles(self.sM.root)
        for parentFolder, encryptedFile in matches:
            decryptedFile = self.eM.Decrypt(encryptedFile, self.user)
            parentFolder.children.remove(encryptedFile)
            parentFolder.Add(decryptedFile)
            self.journalDBAdapter.update(decryptedFile)
        return len(matches)

    # Toggles whether this user's journal entries get encrypted at all.
    # Turning it OFF when it was previously ON bulk-reverts every currently
    # encrypted entry back to plaintext (requires the passphrase, since
    # decrypting needs it) -- the preference means nothing should remain
    # encrypted in the DB once it's off. Turning it back ON later does NOT
    # automatically re-encrypt anything -- existing plaintext entries stay
    # plaintext until encrypt() is run on them again.
    def set_encrypt_choice(self, enabled: bool, passphrase: str = None) -> int:
        wasEnabled = self.user.getEncryptChoice()
        revertedCount = 0
        if wasEnabled and not enabled:
            self._ensurePassphrase(passphrase)
            revertedCount = self._revertAllEncryptedEntriesToPlaintext()

        self.user.setEncryptChoice(enabled)
        self.userDBAdapter.update(self.user.getUsername(), encryptChoice=enabled)
        return revertedCount

    def generate_encrypt_key(self, passphrase: str = None):
        self._ensurePassphrase(passphrase)
        return self.eM.generateEncryptKey(self.user)

    def know_reset_private_key(self, oldPassphrase: str = None, emailCode: str = None, candidateAnswers: dict = None):
        oldPassphrase = self._promptPassphrase("Current passphrase: ", oldPassphrase)
        emailCode = self._promptEmailCode(emailCode)
        return self.eM.knowResetPrivateKey(self.user, oldPassphrase, emailCode, candidateAnswers)

    def setup_security_questions(self, questionAnswers: dict):
        self.eM.setupSecurityQuestions(self.user, questionAnswers)

    def generate_recovery_code(self, passphrase: str = None):
        self._ensurePassphrase(passphrase)
        # eM returns (keyRecord, recoveryCode); the CLI only shows the code.
        _, recoveryCode = self.eM.generateRecoveryCode(self.user)
        return recoveryCode

    def send_email_verification_code(self):
        self.eM.sendEmailVerificationCode(self.user)

    def recover_reset_private_key(self, recoveryCode: str, emailCode: str = None):
        emailCode = self._promptEmailCode(emailCode)
        return self.eM.recoverResetPrivateKey(self.user, recoveryCode, emailCode)

    def wipe_and_reprovision(self, emailCode: str = None):
        emailCode = self._promptEmailCode(emailCode)
        return self.eM.Reprovision(self.user, emailCode)
