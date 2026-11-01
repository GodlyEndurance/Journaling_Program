'''
EncryptionManager.py
Handles encryption and decryption of data within the journaling program.

'''
import os
import sys

from KeyManager import KeyManager
from EncryptedFile import EncryptedFile
from HelpDesk import HelpDesk

# StorageNode/config live in the Journaling package, which has no
# package/path link to Security. Add it to sys.path so they can be imported
# without restructuring the project into packages.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config
from StorageNode import File
from Database import JournalEntryDatabaseAdapter, KeyRecordDatabaseAdapter
from User import User


'''
3 Cases: (for key recovery and encryption management)
Case 1. User remembers their privateKey -> Reset(Private key) and still be able to access previous entries
Case 2. User does not remember their privateKey but remembers their master keys -> Reset(Private key) and still be able to access previous entries
Case 3. User does not remember either of them -> Reset(Private key) but not be able to access previous entries

3 Sections of this file:
Section 1: CYPHER encryption and decryption
Section 2: RESET public key (AES symmetric key)
Section 3: CASES for Changing private key (raw symmetric key)


'''

#  EncryptionManager contains end-to-end operations (for facade pattern class)
# The facade owns persistence and orchestration, while the subsystems own the logic.
# The reason is because subsystems with no DB dependency can be tested and reused in isolation, without
# requiring any other factors (DBs, etc.)

# TODO: Singleton pattern, for unified DB connection and no redundant re-instantiations of manager classes
class EncryptionManager():
    def __init__(self, journalDBAdapter: JournalEntryDatabaseAdapter, keyRecordDBAdapter: KeyRecordDatabaseAdapter):
        self.kM = KeyManager()
        self.hD = HelpDesk(self.kM)

        self.journalDBAdapter = journalDBAdapter
        self.keyRecordDBAdapter = keyRecordDBAdapter

    # self.kM.key only lives in memory for this process's lifetime -- a
    # fresh process (e.g. a new CLI invocation) has no way to know a user's
    # key already exists in keyrecord_db otherwise. Called before any
    # operation that reads/rotates/re-wraps self.kM.key, so those operations
    # behave the same whether or not this is the process that originally
    # generated the key.
    def _ensureKeyLoaded(self, user):
        if self.kM.getKeyRecord() is None:
            existingKey = self.keyRecordDBAdapter.getCurrent(user.getUserID())
            if existingKey is not None:
                self.kM.setKeyRecord(existingKey)

    # ===================== SECTION 1: CYPHER encryption and decryption (always: update(keyRecordDB, journalDB)) =====================
    # CYPHER
    # RQ: If a file is encrypted, every previous file should be encrypted with the same key version to maintain consistency.
    # This allows the user to decrypt all previous entries easily, without having to manage multiple key versions manually.
    # Encrypt the file to be stored in the Journal DB
    # User: getPrivateKey() and for decrypt()
    def Encrypt(self, file: File, user: User, parentFolderID: str = None):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.Encrypt ======")
        self._ensureKeyLoaded(user)
        if self.kM.getKeyRecord() is None:
            # kM gets its "Key" set, to allow for .getKeyRecord() to work correctly.
            self.generateEncryptKey(user)

        # Remember the existing row's identity first -- kM.encryptFile below
        # builds a brand-new EncryptedFile with no entryID/parentFolderID of
        # its own, so without this the re-encrypted content would otherwise
        # get INSERTed as a duplicate row instead of replacing the original.
        # file.getEntryID() works whether file is already an EncryptedFile
        # OR a plain, already-persisted File (one created via e2e.create_page,
        # which now persists immediately -- see Database.py's plaintext_data
        # column) -- entryID/parentFolderID live on the base File class.
        existingEntryID = file.getEntryID()
        existingParentFolderID = file.getParentFolderID()

        # If you are to re-encrypt, first decrypt the file to get its original content.
        # This ensures that if the attacker Eve has access to the user account, 
        # and Eve wants to re-encrypt the file, they will not be able to do so without presenting the information
        # that only the legitimate user can provide, namely the private key phrase.
        if (isinstance(file, EncryptedFile)):
            decryptedFile = self.Decrypt(file, user)
            file = decryptedFile

        
        encryptedFile = self.kM.encryptFile(file, self.kM.getKeyRecord(), user.getPrivateKey())
        encryptedFile.setUserID(user.getUserID())

        if existingEntryID is not None:
            encryptedFile.setEntryID(existingEntryID)
            encryptedFile.setParentFolderID(existingParentFolderID)
            self.journalDBAdapter.update(encryptedFile)
        else:
            # entry_id is a natural key (the entry's own path, not a
            # surrogate UUID -- see 04-journal-db-schema.sql) -- it must be
            # computed and set here, before the very first insert, since
            # JournalEntryDatabaseAdapter.add() no longer generates one.
            entryID = f"{parentFolderID}/{encryptedFile.getName()}" if parentFolderID else encryptedFile.getName()
            encryptedFile.setEntryID(entryID)
            encryptedFile.setParentFolderID(parentFolderID)
            self.journalDBAdapter.add(encryptedFile)

        if (config.TEST_MODE): print(f"====== End EncryptionManager.Encrypt ======\n")
        return encryptedFile

    # CYPHER
    # Decrypt the file from the Journal DB
    # Precondition: the journalDB has ALL entries re-encrypted with the current key version. That is, updateJDB()
    # should have been called IF generateEncryptKey() is done [generateEncryptKey{} -> updateJDB()->Decrypt()]
    # User: getUserID() and getPrivateKey()
    def Decrypt(self, encryptedFile: EncryptedFile, user: User) -> File:
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.Decrypt ======")
        keyRecord = self.kM.getKeyRecord()
        if keyRecord is None:
            keyRecord = self.keyRecordDBAdapter.get(user.getUserID(), encryptedFile.getKeyVersion())

        decryptedFile = self.kM.decryptFile(encryptedFile, user.getPrivateKey(), keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.Decrypt ======\n")
        return decryptedFile

    # UpdateJournalDB() is removed, in favor of generateKeyRecord() which now handles re-encryption of all journal entries.

    # ===================== SECTION 2: RESET public key (AES symmetric key) =====================
    # RESET(AES symmetric key) to encrypt files (requires user's private key)
    # Done when a new encryption key needs to be generated for the user 
    # Triggers all existing journal entries to be re-encrypted under the new key.
    def generateEncryptKey(self, user):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.generateEncryptKey ======")
        self._ensureKeyLoaded(user)
        keyRecord = self.kM.generateKeyRecord(user, self.journalDBAdapter)
        keyRecord.setUserID(user.getUserID())
        self.keyRecordDBAdapter.add(keyRecord)
        if self.kM.previousKey is not None:
            # Persist the old key's RETIRED status too -- it stays in
            # KeyRecordDB (not deleted) so it can't be confused with the
            # active key, but also can't be reused by anyone who obtains it.
            self.keyRecordDBAdapter.update(self.kM.previousKey)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.generateEncryptKey ======\n")
        return keyRecord

    # ===================== SECTION 3: HELP DESK OPERATIONS (to reset private key) =====================
    # Case 1: Helpdesk still needs to authenticate the user for resetting the private key
    def knowResetPrivateKey(self, user, oldPassphrase, newPassphrase, candidateAnswers: dict = None):
        # if the private key is changed, the "public" key will also change accordingly.
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.knowResetPrivateKey ======")
        self._ensureKeyLoaded(user)
        keyRecord = self.hD.knowResetPrivateKey(user, oldPassphrase, newPassphrase, candidateAnswers)
        if keyRecord is not None:
            # Persist the re-wrapped key (same keyVersion, new salt/encryptedKey)
            # so KeyRecordDB reflects the passphrase change.
            self.keyRecordDBAdapter.update(keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.knowResetPrivateKey ======\n")
        return keyRecord

    # Case 1.A+: see HelpDesk.setupSecurityQuestions for the corresponding usage scenario.
    def setupSecurityQuestions(self, user, questionAnswers: dict):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.setupSecurityQuestions ======")
        self.hD.setupSecurityQuestions(user, questionAnswers)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.setupSecurityQuestions ======\n")

    # Case 1.B+: see HelpDesk.generateRecoveryCode for the corresponding usage scenario.
    def generateRecoveryCode(self, user):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.generateRecoveryCode ======")
        self._ensureKeyLoaded(user)
        keyRecord, recoveryCode = self.hD.generateRecoveryCode(user)
        self.keyRecordDBAdapter.update(keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.generateRecoveryCode ======\n")
        # recoveryCode must be shown to the user exactly once here and never logged/stored.
        return recoveryCode

    # Case 2: Helpdesk recovery path using the recovery code
    def recoverResetPrivateKey(self, user, recoveryCode, newPassphrase):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.recoverResetPrivateKey ======")
        self._ensureKeyLoaded(user)
        keyRecord = self.hD.recoverResetPrivateKey(user, recoveryCode, newPassphrase)
        self.keyRecordDBAdapter.update(keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.recoverResetPrivateKey ======\n")
        return keyRecord

    # Case 3: Helpdesk recovery (last resort) when both the passphrase and master key are lost
    def wipeAndReprovision(self, user, newPassphrase):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.wipeAndReprovision ======")
        if (config.TEST_MODE): print(f"Wiping old (undecryptable) data and reprovisioning for user: {user.getUserID()}")
        # The facade owns persistence: wipe the old (now-undecryptable) data
        # BEFORE delegating the crypto side (discard + regenerate) to HelpDesk.
        self.journalDBAdapter.deleteAll(user.getUserID())
        self.keyRecordDBAdapter.deleteAll(user.getUserID())

        keyRecord, recoveryCode = self.hD.wipeAndReprovision(user, newPassphrase)
        keyRecord.setUserID(user.getUserID())
        self.keyRecordDBAdapter.add(keyRecord)

        if (config.TEST_MODE): print(f"====== End EncryptionManager.wipeAndReprovision ======\n")
        # recoveryCode must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode