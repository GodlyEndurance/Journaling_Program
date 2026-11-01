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
from StorageNode import EntryType, Folder, File
from User import User
from KeyRecord import KeyRecord, KeyStatus
from EncryptedFile import EncryptedFile
from Item import Item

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

    def add(self, userID: str, userName: str, email: str, encryptChoice: bool = True):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.add called for userID: {userID}")
        conn = self.connect()
        try:
            conn.execute(
                "INSERT INTO users (user_id, username, email, encrypt_choice) VALUES (%s, %s, %s, %s)",
                (userID, userName, email, encryptChoice),
            )
        except UniqueViolation:
            # email has a UNIQUE constraint -- a collision is very reachable
            # in practice since --username/--email both default to the same
            # placeholder values across every --user-id unless overridden.
            raise ValueError(f"Cannot create user {userID!r}: email {email!r} is already in use by another "
                              "user -- pass a distinct --email.")

    # Returns a populated User() (username/email/userID/encrypt_choice only --
    # password_hash and security_questions are not part of this adapter's
    # declared add()/update() signatures, so they are read back but not
    # reconstructed onto the returned object here). Returns None if no such
    # user exists.
    def get(self, userID: str):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.get called for userID: {userID}")
        conn = self.connect()
        row = conn.execute(
            "SELECT user_id, username, email, encrypt_choice FROM users WHERE user_id = %s", (userID,)
        ).fetchone()
        if row is None:
            return None
        dbUserID, userName, email, encryptChoice = row
        user = User(userName, email)
        user.setUserID(dbUserID)
        user.setEncryptChoice(encryptChoice)
        return user

    def update(self, userID: str, userName: str = None, email: str = None, encryptChoice: bool = None):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.update called for userID: {userID}")
        conn = self.connect()
        if userName is not None:
            conn.execute("UPDATE users SET username = %s WHERE user_id = %s", (userName, userID))
        if email is not None:
            conn.execute("UPDATE users SET email = %s WHERE user_id = %s", (email, userID))
        if encryptChoice is not None:
            conn.execute("UPDATE users SET encrypt_choice = %s WHERE user_id = %s", (encryptChoice, userID))

    def delete(self, userID: str):
        if (config.TEST_MODE): print(f"\nUserDatabaseAdapter.delete called for userID: {userID}")
        conn = self.connect()
        conn.execute("DELETE FROM users WHERE user_id = %s", (userID,))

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
        (dbUserID, keyVersion, encryptedKey, salt, status,
         recoverySalt, recoveryEncryptedKey, createdAt, retiredAt) = row
        keyRecord = KeyRecord(keyVersion, bytes(salt), bytes(encryptedKey))
        keyRecord.setUserID(dbUserID)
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
               (user_id, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (keyRecord.getUserID(), keyRecord.getKeyVersion(), keyRecord.getEncryptedKey(), keyRecord.getSalt(),
             keyRecord.getStatus().value, keyRecord.getRecoverySalt(), keyRecord.getRecoveryEncryptedKey(),
             keyRecord.getCreatedAt(), keyRecord.getRetiredAt()),
        )

    def get(self, userID: str, keyVersion: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.get called for userID: {userID}, keyVersion: {keyVersion}")
        conn = self.connect()
        row = conn.execute(
            """SELECT user_id, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE user_id = %s AND key_version = %s""",
            (userID, keyVersion),
        ).fetchone()
        return self._rowToKeyRecord(row) if row is not None else None

    # Used by EncryptionManager to re-load a user's active key into a fresh
    # KeyManager instance (e.g. a new CLI process) -- at most one row per
    # user should ever have status='Current' by design.
    def getCurrent(self, userID: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.getCurrent called for userID: {userID}")
        conn = self.connect()
        row = conn.execute(
            """SELECT user_id, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE user_id = %s AND status = %s""",
            (userID, KeyStatus.ACTIVE.value),
        ).fetchone()
        return self._rowToKeyRecord(row) if row is not None else None

    def getAll(self, userID: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.getAll called for userID: {userID}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT user_id, key_version, encrypted_key, salt, status, recovery_salt, recovery_encrypted_key, created_at, retired_at
               FROM key_records WHERE user_id = %s ORDER BY key_version""",
            (userID,),
        ).fetchall()
        return [self._rowToKeyRecord(row) for row in rows]

    def update(self, keyRecord: 'KeyRecord'):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.update called for version: {keyRecord.getKeyVersion()}")
        conn = self.connect()
        conn.execute(
            """UPDATE key_records
               SET encrypted_key = %s, salt = %s, status = %s, recovery_salt = %s, recovery_encrypted_key = %s, retired_at = %s
               WHERE user_id = %s AND key_version = %s""",
            (keyRecord.getEncryptedKey(), keyRecord.getSalt(), keyRecord.getStatus().value,
             keyRecord.getRecoverySalt(), keyRecord.getRecoveryEncryptedKey(), keyRecord.getRetiredAt(),
             keyRecord.getUserID(), keyRecord.getKeyVersion()),
        )

    def delete(self, userID: str, keyVersion: str):
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.delete called for userID: {userID}, keyVersion: {keyVersion}")
        conn = self.connect()
        conn.execute("DELETE FROM key_records WHERE user_id = %s AND key_version = %s", (userID, keyVersion))

    def deleteAll(self, userID: str):
        # Implement logic to delete every key record for a user from the database
        # (used by EncryptionManager.wipeAndReprovision when both the passphrase
        # and the recovery code have been lost -- old keys become permanently
        # useless garbage since nothing can ever unwrap them again).
        if (config.TEST_MODE): print(f"\nKeyRecordDatabaseAdapter.deleteAll called for userID: {userID}")
        conn = self.connect()
        conn.execute("DELETE FROM key_records WHERE user_id = %s", (userID,))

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
        (entryID, dbUserID, keyVersion, name, entryType, entryNum,
         isFavorite, dateModified, cyphertext, plaintextData, parentFolderID, itemListJSON, createdAt) = row
        if cyphertext is not None:
            file = EncryptedFile()
            file.setCyphertext(bytes(cyphertext))
            file.setKeyVersion(keyVersion)
        else:
            file = File()
            file.setData(plaintextData or "")
        file.setEntryID(entryID)
        file.setUserID(dbUserID)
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
                """INSERT INTO journal_entries
                   (entry_id, user_id, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                    cyphertext, plaintext_data, parent_folder_id, item_list)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (journalEntry.getEntryID(), journalEntry.getUserID(),
                 journalEntry.getKeyVersion() if isEncrypted else None,
                 journalEntry.getName(), journalEntry.getEntryType().name, journalEntry.getEntryNum(),
                 journalEntry.getFavorite(), journalEntry.getDateModified(),
                 journalEntry.getCyphertext() if isEncrypted else None,
                 None if isEncrypted else journalEntry.getData(),
                 journalEntry.getParentFolderID(), self._itemListToJSON(journalEntry.ItemList)),
            )
        except UniqueViolation:
            raise ValueError(f"An entry already exists at {journalEntry.getEntryID()!r} for this user")

    def getAll(self, userID: str):
        # Implement logic to retrieve all journal entries for a user from the database
        # (used by KeyManager.rotateKey to re-encrypt every entry under a new key)
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.getAll called for userID: {userID}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT entry_id, user_id, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                      cyphertext, plaintext_data, parent_folder_id, item_list, created_at
               FROM journal_entries WHERE user_id = %s""",
            (userID,),
        ).fetchall()
        return [self._rowToFile(row) for row in rows]

    def get(self, userID: str, entryID: str):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.get called for userID: {userID}, entryID: {entryID}")
        conn = self.connect()
        row = conn.execute(
            """SELECT entry_id, user_id, key_version, name, entry_type, entry_num, is_favorite, date_modified,
                      cyphertext, plaintext_data, parent_folder_id, item_list, created_at
               FROM journal_entries WHERE user_id = %s AND entry_id = %s""",
            (userID, entryID),
        ).fetchone()
        return self._rowToFile(row) if row is not None else None

    def update(self, journalEntry: 'JournalEntry'):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.update called")
        isEncrypted = isinstance(journalEntry, EncryptedFile)
        conn = self.connect()
        conn.execute(
            """UPDATE journal_entries
               SET key_version = %s, name = %s, entry_type = %s, entry_num = %s,
                   is_favorite = %s, date_modified = %s, cyphertext = %s, plaintext_data = %s,
                   parent_folder_id = %s, item_list = %s
               WHERE user_id = %s AND entry_id = %s""",
            (journalEntry.getKeyVersion() if isEncrypted else None,
             journalEntry.getName(), journalEntry.getEntryType().name,
             journalEntry.getEntryNum(), journalEntry.getFavorite(), journalEntry.getDateModified(),
             journalEntry.getCyphertext() if isEncrypted else None,
             None if isEncrypted else journalEntry.getData(),
             journalEntry.getParentFolderID(), self._itemListToJSON(journalEntry.ItemList),
             journalEntry.getUserID(), journalEntry.getEntryID()),
        )

    # Renames the row's own entry_id itself (its path changed because its
    # name, or the folder it's filed under, changed) -- unlike update(),
    # which only touches the row's non-key columns. journalEntry must
    # already carry its NEW entry_id/parent_folder_id; oldEntryID identifies
    # which existing row to retarget.
    def rename(self, userID: str, oldEntryID: str, journalEntry: 'JournalEntry'):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.rename called: {oldEntryID} -> {journalEntry.getEntryID()}")
        conn = self.connect()
        try:
            conn.execute(
                """UPDATE journal_entries
                   SET entry_id = %s, name = %s, parent_folder_id = %s
                   WHERE user_id = %s AND entry_id = %s""",
                (journalEntry.getEntryID(), journalEntry.getName(), journalEntry.getParentFolderID(), userID, oldEntryID),
            )
        except UniqueViolation:
            raise ValueError(f"An entry already exists at {journalEntry.getEntryID()!r} for this user")

    def delete(self, userID: str, entryID: str):
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.delete called for userID: {userID}, entryID: {entryID}")
        conn = self.connect()
        conn.execute("DELETE FROM journal_entries WHERE user_id = %s AND entry_id = %s", (userID, entryID))

    def deleteAll(self, userID: str):
        # Implement logic to delete every journal entry for a user from the database
        # (used by EncryptionManager.wipeAndReprovision -- entries encrypted under
        # a key nobody can unwrap anymore are permanently undecryptable garbage,
        # so an honest "lost access" recovery wipes them rather than keeping them around)
        if (config.TEST_MODE): print(f"\nJournalEntryDatabaseAdapter.deleteAll called for userID: {userID}")
        conn = self.connect()
        conn.execute("DELETE FROM journal_entries WHERE user_id = %s", (userID,))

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
        (folderID, userID, name, parentFolderID, isLocked, createdAt) = row
        folder = Folder(isLocked=isLocked)
        folder.setFolderID(folderID)
        folder.setParentFolderID(parentFolderID)
        folder.setName(name)
        return folder

    # folder_id is a natural key (the folder's own path -- see
    # 05-storage-folders-schema.sql) that the caller must set on folder
    # BEFORE calling this -- unlike a surrogate key, it is never DB-generated.
    def add(self, folder: 'Folder', userID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.add called for folderID: {folder.getFolderID()}")
        conn = self.connect()
        try:
            conn.execute(
                """INSERT INTO storage_folders (folder_id, user_id, name, parent_folder_id, is_locked)
                   VALUES (%s, %s, %s, %s, %s)""",
                (folder.getFolderID(), userID, folder.getName(), folder.getParentFolderID(), folder.isLocked),
            )
        except UniqueViolation:
            raise ValueError(f"A folder already exists at {folder.getFolderID()!r} for this user")

    def getAll(self, userID: str):
        # Used by e2e.py on startup to rebuild a user's whole folder tree.
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.getAll called for userID: {userID}")
        conn = self.connect()
        rows = conn.execute(
            """SELECT folder_id, user_id, name, parent_folder_id, is_locked, created_at
               FROM storage_folders WHERE user_id = %s""",
            (userID,),
        ).fetchall()
        return [self._rowToFolder(row) for row in rows]

    def get(self, userID: str, folderID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.get called for userID: {userID}, folderID: {folderID}")
        conn = self.connect()
        row = conn.execute(
            """SELECT folder_id, user_id, name, parent_folder_id, is_locked, created_at
               FROM storage_folders WHERE user_id = %s AND folder_id = %s""",
            (userID, folderID),
        ).fetchone()
        return self._rowToFolder(row) if row is not None else None

    def update(self, folder: 'Folder', userID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.update called for folderID: {folder.getFolderID()}")
        conn = self.connect()
        conn.execute(
            """UPDATE storage_folders
               SET name = %s, parent_folder_id = %s, is_locked = %s
               WHERE user_id = %s AND folder_id = %s""",
            (folder.getName(), folder.getParentFolderID(), folder.isLocked, userID, folder.getFolderID()),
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
    def rename(self, userID: str, oldFolderID: str, folder: 'Folder'):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.rename called: {oldFolderID} -> {folder.getFolderID()}")
        conn = self.connect()
        try:
            conn.execute(
                """UPDATE storage_folders
                   SET folder_id = %s, name = %s
                   WHERE user_id = %s AND folder_id = %s""",
                (folder.getFolderID(), folder.getName(), userID, oldFolderID),
            )
        except UniqueViolation:
            raise ValueError(f"A folder already exists at {folder.getFolderID()!r} for this user")

    # ON DELETE CASCADE (storage_folders -> storage_folders, and
    # storage_folders -> journal_entries) handles removing subfolders and
    # the entries filed under them automatically.
    def delete(self, userID: str, folderID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.delete called for userID: {userID}, folderID: {folderID}")
        conn = self.connect()
        conn.execute("DELETE FROM storage_folders WHERE user_id = %s AND folder_id = %s", (userID, folderID))

    def deleteAll(self, userID: str):
        if (config.TEST_MODE): print(f"\nStorageFolderDatabaseAdapter.deleteAll called for userID: {userID}")
        conn = self.connect()
        conn.execute("DELETE FROM storage_folders WHERE user_id = %s", (userID,))
