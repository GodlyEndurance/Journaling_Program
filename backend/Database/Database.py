'''
Database.py

Manages database interactions within the journaling program.

'''
import os
import sys
import json

import psycopg
from psycopg.errors import UniqueViolation

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config
from StorageNode import EntryType, Folder, File, TemplateType
from User import User
from KeyRecord import KeyRecord, KeyStatus
from EncryptedFile import EncryptedFile
from Item import Item
from Tag import Tag

# TODO: Singleton pattern can be applied to ensure a single database connection instance.
class DatabaseAdapter():
    def __init__(self, connectionString: str):
        self.connectionString = connectionString

    def connect(self):
        raise BaseException("Function to be used within a subclass")

    def disconnect(self):
        raise BaseException("Function to be used within a subclass")

    def add(self):
        raise BaseException("Function to be used within a subclass")

    def get(self):
        raise BaseException("Function to be used within a subclass")

    def getAll(self):
        raise BaseException("Function to be used within a subclass")

    def update(self):
        raise BaseException("Function to be used within a subclass")

    def delete(self):
        raise BaseException("Function to be used within a subclass")

    def deleteAll(self):
        raise BaseException("Function to be used within a subclass")
    
# TODO: Singleton pattern can be applied to ensure a single database connection instance.
# Stores User() information
class UserDatabaseAdapter(DatabaseAdapter):
    def __init__(self, connectionString: str):
        super().__init__(connectionString)
        self._conn = None

    # Lazily opens (and caches) the connection on first use; autocommit means
    # every statement below takes effect immediately, with no explicit
    # commit() needed -- simplest correct option for short-lived CLI calls.
    def connect(self):
        if self._conn is None or self._conn.closed:
            if (config.TEST_MODE): print(f"\nUserDatabaseAdapter connecting...")
            self._conn = psycopg.connect(self.connectionString, autocommit=True)
        return self._conn

    def disconnect(self):
        if self._conn is not None and not self._conn.closed:
            if (config.TEST_MODE): print(f"\nUserDatabaseAdapter disconnecting...")
            self._conn.close()

    def add(self, username: str, email: str, encryptChoice: bool = True):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.add called for username: {username}")
        conn = self.connect()
        try:
            conn.execute(
                "INSERT INTO users (username, email, encrypt_choice) VALUES (%s, %s, %s)",
                (username, email, encryptChoice),
            )
        except UniqueViolation:
            # username is the PRIMARY KEY and email is UNIQUE -- either can collide.
            raise ValueError(f"Cannot create user {username!r}: that username or email {email!r} is already "
                              "in use by another user -- pass a distinct --username/--email.")

    # Returns a populated User() (username/email/encrypt_choice only --
    # password_hash and security_questions are not part of this adapter's
    # declared add()/update() signatures, so they are read back but not
    # reconstructed onto the returned object here). Returns None if no such
    # user exists.
    def get(self, username: str):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.get called for username: {username}")
        conn = self.connect()
        row = conn.execute(
            "SELECT username, email, encrypt_choice FROM users WHERE username = %s", (username,)
        ).fetchone()
        if row is None:
            return None
        dbUsername, email, encryptChoice = row
        user = User(dbUsername, email)
        user.setEncryptChoice(encryptChoice)
        return user

    # The username itself is never updated -- it is the primary key every
    # other table references, so it cannot change after registration.
    def update(self, username: str, email: str = None, encryptChoice: bool = None):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.update called for username: {username}")
        conn = self.connect()
        if email is not None:
            conn.execute("UPDATE users SET email = %s WHERE username = %s", (email, username))
        if encryptChoice is not None:
            conn.execute("UPDATE users SET encrypt_choice = %s WHERE username = %s", (encryptChoice, username))

    def delete(self, username: str):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.delete called for username: {username}")
        conn = self.connect()
        conn.execute("DELETE FROM users WHERE username = %s", (username,))

# TODO: Singleton pattern can be applied to ensure a single database connection instance.
# Stores KeyRecord() information
class KeyRecordDatabaseAdapter(DatabaseAdapter):
    def __init__(self, connectionString: str):
        super().__init__(connectionString)
        self._conn = None

    def connect(self):
        if self._conn is None or self._conn.closed:
            if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter connecting...")
            self._conn = psycopg.connect(self.connectionString, autocommit=True)
        return self._conn

    def disconnect(self):
        if self._conn is not None and not self._conn.closed:
            if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter disconnecting...")
            self._conn.close()

    # PRIVATE - row <-> KeyRecord mapping shared by get/getAll.
    def _rowToKeyRecord(self, row) -> KeyRecord:
        (dbUsername, keyVersion, encryptedKey, salt, status,
         recoverySalt, recoveryEncryptedKey, createdAt, retiredAt) = row
        keyRecord = KeyRecord(keyVersion, bytes(salt), bytes(encryptedKey))
        keyRecord.setUsername(dbUsername)
        keyRecord.setStatus(KeyStatus(status))
        keyRecord.setCreatedAt(createdAt)
        keyRecord.setRetiredAt(retiredAt)
        if recoverySalt is not None:
            keyRecord.setRecoverySalt(bytes(recoverySalt))
        if recoveryEncryptedKey is not None:
            keyRecord.setRecoveryEncryptedKey(bytes(recoveryEncryptedKey))
        return keyRecord

    def add(self, keyRecord: 'KeyRecord'):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.add called for version: {keyRecord.getKeyVersion()}")
        conn = self.connect()
        conn.execute(
            """INSERT INTO key_records
               (username, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (keyRecord.getUsername(), keyRecord.getKeyVersion(), keyRecord.getEncryptedKey(), keyRecord.getSalt(),
             keyRecord.getStatus().value, keyRecord.getRecoverySalt(), keyRecord.getRecoveryEncryptedKey(),
             keyRecord.getCreatedAt(), keyRecord.getRetiredAt()),
        )

    def get(self, username: str, keyVersion: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.get called for username: {username}, keyVersion: {keyVersion}")
        conn = self.connect()
        row = conn.execute(
            """SELECT username, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE username = %s AND key_version = %s""",
            (username, keyVersion),
        ).fetchone()
        return self._rowToKeyRecord(row) if row is not None else None

    # Used by EncryptionManager to re-load a user's active key into a fresh
    # KeyManager instance (e.g. a new CLI process) -- at most one row per
    # user should ever have status='Current' by design.
    def getCurrent(self, username: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.getCurrent called for username: {username}")
        conn = self.connect()
        row = conn.execute(
            """SELECT username, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE username = %s AND status = %s""",
            (username, KeyStatus.ACTIVE.value),
        ).fetchone()
        return self._rowToKeyRecord(row) if row is not None else None

    def getAll(self, username: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.getAll called for username: {username}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT username, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE username = %s ORDER BY key_version""",
            (username,),
        ).fetchall()
        return [self._rowToKeyRecord(row) for row in rows]

    def update(self, keyRecord: 'KeyRecord'):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.update called for version: {keyRecord.getKeyVersion()}")
        conn = self.connect()
        conn.execute(
            """UPDATE key_records
               SET encrypted_key = %s, salt = %s, status = %s, recovery_salt = %s, recovery_encrypted_key = %s, retired_at = %s
               WHERE username = %s AND key_version = %s""",
            (keyRecord.getEncryptedKey(), keyRecord.getSalt(), keyRecord.getStatus().value,
             keyRecord.getRecoverySalt(), keyRecord.getRecoveryEncryptedKey(), keyRecord.getRetiredAt(),
             keyRecord.getUsername(), keyRecord.getKeyVersion()),
        )

    def delete(self, username: str, keyVersion: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.delete called for username: {username}, keyVersion: {keyVersion}")
        conn = self.connect()
        conn.execute("DELETE FROM key_records WHERE username = %s AND key_version = %s", (username, keyVersion))

    def deleteAll(self, username: str):
        # Implement logic to delete every key record for a user from the database
        # (used by EncryptionManager.Reprovision when both the passphrase
        # and the recovery code have been lost -- old keys become permanently
        # useless garbage since nothing can ever unwrap them again).
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.deleteAll called for username: {username}")
        conn = self.connect()
        conn.execute("DELETE FROM key_records WHERE username = %s", (username,))

# TODO: Singleton pattern can be applied to ensure a single database connection instance.
# Stores StorageNode() information
class JournalEntryDatabaseAdapter(DatabaseAdapter):
    def __init__(self, connectionString: str):
        super().__init__(connectionString)
        self._conn = None

    def connect(self):
        if self._conn is None or self._conn.closed:
            if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter connecting...")
            self._conn = psycopg.connect(self.connectionString, autocommit=True)
        return self._conn

    def disconnect(self):
        if self._conn is not None and not self._conn.closed:
            if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter disconnecting...")
            self._conn.close()

    # PRIVATE - row <-> File/EncryptedFile mapping shared by get/getAll.
    # Returns an EncryptedFile if the row's content has been encrypted
    # (cyphertext IS NOT NULL), or a plain File with real, readable content
    # if it hasn't (plaintext_data IS NOT NULL) -- see 04-journal-db-schema.sql's
    # CHECK constraint, which guarantees exactly one of the two is set.
    def _rowToFile(self, row):
        (entryID, dbUsername, keyVersion, name, entryType, entryNum,
         isFavorite, dateModified, cyphertext, plaintextData, parentFolderID, itemListJSON, createdAt) = row
        if cyphertext is not None:
            file = EncryptedFile()
            file.setCyphertext(bytes(cyphertext))
            file.setKeyVersion(keyVersion)
        else:
            file = File()
            file.setData(plaintextData or "")
        file.setEntryID(entryID)
        file.setUsername(dbUsername)
        file.setName(name)
        file.setEntryType(EntryType[entryType])  # Postgres enum stores 'D'/'W'/'M'/'Y' (the NAME, not the int value)
        file.setEntryNum(entryNum)
        file.setFavorite(isFavorite)
        file.setDateModified(dateModified)
        file.setParentFolderID(parentFolderID)
        file.ItemList = self._itemListFromJSON(itemListJSON)
        file.setCreationTime(createdAt)
        if cyphertext is None:
            # Unencrypted: content is already readable in plaintextData, no
            # passphrase needed -- fill in each item's content right away
            # (mirrors what KeyManager.decryptFile does after an actual decrypt).
            file.populateItemContentFromData()
        return file

    # PRIVATE - ItemList <-> item_list column (de)serialization. Stores only
    # id/position/timestamp, deliberately NOT content -- content is already
    # embedded (marked by id) in cyphertext/plaintext_data itself (see
    # File.syncDataFromItems/populateItemContentFromData), so this column
    # holds no sensitive data and is kept as plain, unencrypted JSON.
    def _itemListToJSON(self, itemList) -> str:
        return json.dumps([
            {"id": item.get_id(), "position": item.get_position(), "timestamp": item.get_timestamp()}
            for item in itemList
        ])

    def _itemListFromJSON(self, itemListJSON) -> list:
        if not itemListJSON:
            return []
        items = []
        for entry in json.loads(itemListJSON):
            item = Item("")  # content filled in later by populateItemContentFromData, once decrypted
            item.set_id(entry.get("id"))
            item.set_position(entry.get("position"))
            item.set_timestamp(entry.get("timestamp"))
            items.append(item)
        return items

    # entry_id is a natural key (the entry's own path -- see
    # 04-journal-db-schema.sql) that the caller must set on journalEntry
    # BEFORE calling this -- unlike a surrogate key, it is never DB-generated.
    # journalEntry may be a plain File (not yet encrypted -- persists its
    # real content into plaintext_data) or an EncryptedFile (persists into
    # cyphertext instead); never both.
    def add(self, journalEntry: 'JournalEntry'):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.add called for entryID: {journalEntry.getEntryID()}")
        isEncrypted = isinstance(journalEntry, EncryptedFile)
        conn = self.connect()
        try:
            conn.execute(
                """INSERT INTO index_entries
                   (entry_id, username, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                    cyphertext, plaintext_data, parent_folder_id, item_list)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (journalEntry.getEntryID(), journalEntry.getUsername(),
                 journalEntry.getKeyVersion() if isEncrypted else None,
                 journalEntry.getName(), journalEntry.getEntryType().name, journalEntry.getEntryNum(),
                 journalEntry.getFavorite(), journalEntry.getDateModified(),
                 journalEntry.getCyphertext() if isEncrypted else None,
                 None if isEncrypted else journalEntry.getData(),
                 journalEntry.getParentFolderID(), self._itemListToJSON(journalEntry.ItemList)),
            )
        except UniqueViolation:
            raise ValueError(f"An entry already exists at {journalEntry.getEntryID()!r} for this user")

    def getAll(self, username: str):
        # Implement logic to retrieve all journal entries for a user from the database
        # (used by KeyManager.rotateKey to re-encrypt every entry under a new key)
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.getAll called for username: {username}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT entry_id, username, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                      cyphertext, plaintext_data, parent_folder_id, item_list, created_at
               FROM index_entries WHERE username = %s""",
            (username,),
        ).fetchall()
        return [self._rowToFile(row) for row in rows]

    def get(self, username: str, entryID: str):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.get called for username: {username}, entryID: {entryID}")
        conn = self.connect()
        row = conn.execute(
            """SELECT entry_id, username, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                      cyphertext, plaintext_data, parent_folder_id, item_list, created_at
               FROM index_entries WHERE username = %s AND entry_id = %s""",
            (username, entryID),
        ).fetchone()
        return self._rowToFile(row) if row is not None else None

    def update(self, journalEntry: 'JournalEntry'):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.update called")
        isEncrypted = isinstance(journalEntry, EncryptedFile)
        conn = self.connect()
        conn.execute(
            """UPDATE index_entries
               SET key_version = %s, name = %s, entry_type = %s, entry_num = %s,
                   is_favorite = %s, date_modified = %s, cyphertext = %s, plaintext_data = %s,
                   parent_folder_id = %s, item_list = %s
               WHERE username = %s AND entry_id = %s""",
            (journalEntry.getKeyVersion() if isEncrypted else None,
             journalEntry.getName(), journalEntry.getEntryType().name,
             journalEntry.getEntryNum(), journalEntry.getFavorite(), journalEntry.getDateModified(),
             journalEntry.getCyphertext() if isEncrypted else None,
             None if isEncrypted else journalEntry.getData(),
             journalEntry.getParentFolderID(), self._itemListToJSON(journalEntry.ItemList),
             journalEntry.getUsername(), journalEntry.getEntryID()),
        )

    # Renames the row's own entry_id itself (its path changed because its
    # name, or the folder it's filed under, changed) -- unlike update(),
    # which only touches the row's non-key columns. journalEntry must
    # already carry its NEW entry_id/parent_folder_id; oldEntryID identifies
    # which existing row to retarget.
    def rename(self, username: str, oldEntryID: str, journalEntry: 'JournalEntry'):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.rename called: {oldEntryID} -> {journalEntry.getEntryID()}")
        conn = self.connect()
        try:
            conn.execute(
                """UPDATE index_entries
                   SET entry_id = %s, name = %s, parent_folder_id = %s
                   WHERE username = %s AND entry_id = %s""",
                (journalEntry.getEntryID(), journalEntry.getName(), journalEntry.getParentFolderID(), username, oldEntryID),
            )
        except UniqueViolation:
            raise ValueError(f"An entry already exists at {journalEntry.getEntryID()!r} for this user")

    def delete(self, username: str, entryID: str):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.delete called for username: {username}, entryID: {entryID}")
        conn = self.connect()
        conn.execute("DELETE FROM index_entries WHERE username = %s AND entry_id = %s", (username, entryID))

    def deleteAll(self, username: str):
        # Implement logic to delete every journal entry for a user from the database
        # (used by EncryptionManager.Reprovision -- entries encrypted under
        # a key nobody can unwrap anymore are permanently undecryptable garbage,
        # so an honest "lost access" recovery wipes them rather than keeping them around)
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.deleteAll called for username: {username}")
        conn = self.connect()
        conn.execute("DELETE FROM index_entries WHERE username = %s", (username,))

# TODO: Singleton pattern can be applied to ensure a single database connection instance.
# Stores Folder() information -- see 05-storage-folders-schema.sql. Deliberately
# plaintext (folder names/structure are organizational metadata, not journal
# content); mirrors Folder's folderID/parentFolderID fields in StorageNode.py.
class StorageFolderDatabaseAdapter(DatabaseAdapter):
    def __init__(self, connectionString: str):
        super().__init__(connectionString)
        self._conn = None

    def connect(self):
        if self._conn is None or self._conn.closed:
            if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter connecting...")
            self._conn = psycopg.connect(self.connectionString, autocommit=True)
        return self._conn

    def disconnect(self):
        if self._conn is not None and not self._conn.closed:
            if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter disconnecting...")
            self._conn.close()

    # PRIVATE - row <-> Folder mapping shared by get/getAll.
    def _rowToFolder(self, row) -> Folder:
        (folderID, username, name, parentFolderID, isLocked, createdAt) = row
        folder = Folder(isLocked=isLocked)
        folder.setFolderID(folderID)
        folder.setParentFolderID(parentFolderID)
        folder.setName(name)
        return folder

    # folder_id is a natural key (the folder's own path -- see
    # 05-storage-folders-schema.sql) that the caller must set on folder
    # BEFORE calling this -- unlike a surrogate key, it is never DB-generated.
    def add(self, folder: 'Folder', username: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.add called for folderID: {folder.getFolderID()}")
        conn = self.connect()
        try:
            conn.execute(
                """INSERT INTO storage_folders (folder_id, username, name, parent_folder_id, is_locked)
                   VALUES (%s, %s, %s, %s, %s)""",
                (folder.getFolderID(), username, folder.getName(), folder.getParentFolderID(), folder.isLocked),
            )
        except UniqueViolation:
            raise ValueError(f"A folder already exists at {folder.getFolderID()!r} for this user")

    def getAll(self, username: str):
        # Used by e2e.py on startup to rebuild a user's whole folder tree.
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.getAll called for username: {username}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT folder_id, username, name, parent_folder_id, is_locked, created_at
               FROM storage_folders WHERE username = %s""",
            (username,),
        ).fetchall()
        return [self._rowToFolder(row) for row in rows]

    def get(self, username: str, folderID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.get called for username: {username}, folderID: {folderID}")
        conn = self.connect()
        row = conn.execute(
            """SELECT folder_id, username, name, parent_folder_id, is_locked, created_at
               FROM storage_folders WHERE username = %s AND folder_id = %s""",
            (username, folderID),
        ).fetchone()
        return self._rowToFolder(row) if row is not None else None

    def update(self, folder: 'Folder', username: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.update called for folderID: {folder.getFolderID()}")
        conn = self.connect()
        conn.execute(
            """UPDATE storage_folders
               SET name = %s, parent_folder_id = %s, is_locked = %s
               WHERE username = %s AND folder_id = %s""",
            (folder.getName(), folder.getParentFolderID(), folder.isLocked, username, folder.getFolderID()),
        )

    # Renames the row's own folder_id itself (its path changed because its
    # name, or an ancestor's name, changed) -- unlike update(), which only
    # touches the row's non-key columns. ON UPDATE CASCADE (see
    # 05-storage-folders-schema.sql) automatically repoints direct
    # children's parent_folder_id FK to the new value; it is e2e.py's job
    # to then also recompute + persist each descendant's OWN folder_id
    # (this only fixes the FK pointer, not the text content of a path).
    # folder must already carry its NEW folder_id; oldFolderID identifies
    # which existing row to retarget.
    def rename(self, username: str, oldFolderID: str, folder: 'Folder'):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.rename called: {oldFolderID} -> {folder.getFolderID()}")
        conn = self.connect()
        try:
            conn.execute(
                """UPDATE storage_folders
                   SET folder_id = %s, name = %s
                   WHERE username = %s AND folder_id = %s""",
                (folder.getFolderID(), folder.getName(), username, oldFolderID),
            )
        except UniqueViolation:
            raise ValueError(f"A folder already exists at {folder.getFolderID()!r} for this user")

    # ON DELETE CASCADE (storage_folders -> storage_folders, and
    # storage_folders -> index_entries) handles removing subfolders and
    # the entries filed under them automatically.
    def delete(self, username: str, folderID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.delete called for username: {username}, folderID: {folderID}")
        conn = self.connect()
        conn.execute("DELETE FROM storage_folders WHERE username = %s AND folder_id = %s", (username, folderID))

    def deleteAll(self, username: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.deleteAll called for username: {username}")
        conn = self.connect()
        conn.execute("DELETE FROM storage_folders WHERE username = %s", (username,))

class StorageTagDatabaseAdapter(DatabaseAdapter):
    '''
    1. Tags should be stored in a "tags" table. It should have its own DB for this, to avoid placing tags in a template's DB, which could lead to redundancy and inconsistency for future maintenance. 

        Given that searching for some tag means you have to call all the DBs for said tag, it may be more convenient to share tags across templates.

    2. There must be an extra column of what file is associated with for the respective tag (with the filename hierarchy directory (e.g., folder1/folder2/filename)).
        This is because if a TAG's name is edited, it would mean that all references to this tag in the associated files must be updated accordingly.
        It would take considerable effort to check every file for references to the tag and update them accordingly if the tag's name changes.

    '''

    def __init__(self, connectionString: str):
        super().__init__(connectionString)
        self._conn = None

    def connect(self):
        if not self._conn:
            self._conn = psycopg2.connect(
                dbname=config.DB_NAME,
                user=config.DB_USER,
                password=config.DB_PASSWORD,
                host=config.DB_HOST,
                port=config.DB_PORT
            )
        return self._conn

    '''
    Contracted operations:
    1. Retrieve tags by name
    2. Retrieve tags by associated file
    3. Delete tags by name
    4. Delete tags by associated file

    # Adding a new tag to the database
    5. Add a new tag

    # Editing tags in the database
    6. Rename a tag

    '''

    ''' 1. Retrieving tags from the database '''
    def getTagByName(self, name: str):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("SELECT * FROM tags WHERE name = %s", (name,))
        tag = cur.fetchone()
        cur.close()
        return tag

    ''' 2. Retrieving tags by associated file '''
    def getTagsByAssociatedFile(self, filename: str):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("SELECT * FROM tags WHERE associated_file = %s", (filename,))
        tags = cur.fetchall()
        cur.close()
        return tags

    ''' 3. Deleting tags from the database '''
    def deleteTagByName(self, tagName: str):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("DELETE FROM tags WHERE name = %s", (tagName,))
        conn.commit()
        cur.close()

        for associated_file in self.getAssociatedFilesByTag(tagName):
            self.deleteTagFromAssociatedFile([associated_file], tagName)


    ''' 5. Adding a new tag to the database '''
    def addTag(self, tagName: str, associated_file: str):
        conn = self.connect()
        cur = conn.cursor()
        cur.execute("INSERT INTO tags (name, associated_file) VALUES (%s, %s)", (tagName, associated_file))
        conn.commit()
        cur.close()

    ''' 6. Associate file with a tag in the database '''
    def bindTag_withFile(self, associated_file: File, tag: Tag):
        '''
        Contracted operations:
        1. Check if the associated file has a template set
        2. Go to the respective template table and bind the particular associated file's column for tag(s)
                This is different from updateTagWithAssociatedFiles, as this one does not require a pre-existing tag name.
        3. Close the database connection after committing the changes.
        '''

        ''' 1. Check if the associated file has a template set '''
        if (associated_file.getTemplate() == None): raise ValueError("File must have a template set before updating associated file.")

        ''' 2. Go to the respective template table and bind the particular associated file's column for tag(s) '''
        conn = self.connect()
        cur = conn.cursor()

         # NOTE: not sure if this overwrites or appends to the existing associated_file field in the template tables
        if (associated_file.getTemplate() == TemplateType.EDUCATION):
            cur.execute("UPDATE education_template SET associated_file = %s WHERE associated_file = %s", (associated_file.getFileUniqueID(), tag.getName()))
        elif (associated_file.getTemplate() == TemplateType.JOURNAL):
            cur.execute("UPDATE journal_template SET associated_file = %s WHERE associated_file = %s", (associated_file.getName(), tag.getName()))
        elif (associated_file.getTemplate() == TemplateType.WORK):
            cur.execute("UPDATE work_template SET associated_file = %s WHERE associated_file = %s", (associated_file.getName(), tag.getName()))

        ''' 3. Close the database connection after committing the changes. '''
        conn.commit()
        cur.close()

    '''7. Unbinding a file from a tag in the database '''
    def unbindTag_fromFile(self, associated_file: File, tag: Tag):

        '''
        Contracted operations:
        1. Check if the associated file has a template set
        2. Go to the respective template table and unbind the particular associated file's column for tag(s)
        3. Close the database connection after committing the changes.
        '''

        ''' 1. Check if the associated file has a template set '''
        if (associated_file.getTemplate() == None): raise ValueError("File must have a template set before updating associated file.")

        ''' 2. Go to the respective template table and unbind the particular associated file's column for tag(s) '''
        conn = self.connect()
        cur = conn.cursor()

        if (associated_file.getTemplate() == TemplateType.EDUCATION):
            cur.execute("UPDATE education_template SET associated_file = NULL WHERE associated_file = %s", (tag.getName(),))
        elif (associated_file.getTemplate() == TemplateType.JOURNAL):
            cur.execute("UPDATE journal_template SET associated_file = NULL WHERE associated_file = %s", (tag.getName(),))
        elif (associated_file.getTemplate() == TemplateType.WORK):
            cur.execute("UPDATE work_template SET associated_file = NULL WHERE associated_file = %s", (tag.getName(),))

        ''' 3. Close the database connection after committing the changes. '''
        conn.commit()
        cur.close()
  

    ''' 7. Renaming a tag in the database '''
    def renameTag(self, tag: Tag, new_name: str):

        if tag.getName() is None:
            raise ValueError("Tag must have a valid name before renaming.")

        if self.getTagByName(new_name) is not None:
            raise ValueError("A tag with the new name already exists.")

        if tag.getName() == new_name:
            return

        self.updateTagName(tag.getName(), new_name) # within Tag DB

        for tagged_file in tag.getAssociatedFiles():
            self.updateTagWithAssociatedFiles(tagged_file.getTemplate(), tag.getName(), new_name) # within Template DBs (updates any previously bound associated file(s) with the tag's new name)



    
    # PRIVATE
    def updateTagName(self, old_name: str, new_name: str):
        ''' Contracted operations:
        1. Edit the tag name in the tag table WITHIN the tag DB

        DB: Tag
        Used by: renameTag
        '''

        conn = self.connect()
        cur = conn.cursor()
        
            
        cur.execute("UPDATE tags SET name = %s WHERE name = %s", (new_name, old_name))
        conn.commit()
        cur.close()


    def updateTagWithAssociatedFiles(self, template_type: TemplateType, old_name: str, new_name: str):
        # Update the associated files for said tag WITHIN the tag table in the tag DB

        ''' Contracted operations:
        1. Update the associated files with the tag's new name  WITHIN the respective template DBs

        DB: Templates
        Used by: renameTag
        '''
        conn = self.connect()
        cur = conn.cursor()

        # NOTE: not sure if this overwrites or appends to the existing associated_file field in the template tables
        if template_type == TemplateType.EDUCATION:
            cur.execute("UPDATE education_template SET associated_file = %s WHERE associated_file = %s", (new_name, old_name))
        elif template_type == TemplateType.JOURNAL:
            cur.execute("UPDATE journal_template SET associated_file = %s WHERE associated_file = %s", (new_name, old_name))
        elif template_type == TemplateType.WORK:
            cur.execute("UPDATE work_template SET associated_file = %s WHERE associated_file = %s", (new_name, old_name))

        conn.commit()
        cur.close()

    ''' 4. Deleting tags from associated files '''
    def deleteTagFromAssociatedFile(self, associatedFileList: list, tag_name: str):
        '''
        Contracted operations:
        1. Iterate through the list of associated files
        2. Delete the particular tag name from each associated file

        DB: Templates
        Used by: deleteTagByName
        '''

        conn = self.connect()
        cur = conn.cursor()

        for associated_file in associatedFileList:
            cur.execute("DELETE FROM tags WHERE associated_file = %s AND name = %s", (associated_file, tag_name))
        conn.commit()
        cur.close()
  
    
    
