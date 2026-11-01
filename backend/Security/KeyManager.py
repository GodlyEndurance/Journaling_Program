'''
KeyManager.py

Manages encryption keys within the journaling program.
'''
import os
import sys
import secrets
import hmac
from datetime import datetime

from cryptography.exceptions import InvalidTag

from Cypher import Cypher
from KeyRecord import KeyRecord, KeyStatus
from EncryptedFile import EncryptedFile

# StorageNode/File live in the Journaling package, which has no package/path
# link to Security. Add it to sys.path so File can be imported for use as
# the decrypted return type without restructuring the project into packages.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

from StorageNode import File
import config


# Raised when an entry cannot be decrypted (wrong passphrase/key or tampered data).
class CorruptedEntryError(Exception): pass


class SecurityVerificationError(Exception): pass



'''
3 Sections of this file:
Section 1: CYPHER encryption and decryption
Section 2: RESET public key (AES symmetric key)
Section 3: CASES for Changing private key (raw symmetric key)
'''

# TODO: Singleton pattern, for unified DB connection and no redundant re-instantiations of manager classes
class KeyManager():
    def __init__(self):
        # KeyRecords are the DataKey holders, each containing a unique (encrypted) data key and its associated metadata
        self.key: KeyRecord = None
        self.previousKey: KeyRecord = None  # implicitly retired by the last generateKeyRecord() call, if any
        self.Cypher = Cypher()

    def getCurrentKeyVersion(self) -> int:
        if self.key:
            version = self.key.getKeyVersion()
        else:
            version = 0
        print(f"\nGetting current key version: {version}")
        return version

    # This function is for testing
    def getKeyRecord(self) -> 'KeyRecord':
        print(f"\nGetting key record: {self.key}")
        return self.key

    # Lets a facade (EncryptionManager) re-populate self.key from a
    # KeyRecord loaded out of keyrecord_db -- needed because self.key only
    # lives in memory for this process's lifetime, so a fresh process has
    # no way to know a user's key already exists otherwise.
    def setKeyRecord(self, keyRecord: 'KeyRecord'):
        if (config.TEST_MODE): print(f"\nSetting key record: {keyRecord}")
        self.key = keyRecord
        if (config.TEST_MODE): print(f"Key record set to: {self.key}")
    
    # ===================== SECTION 1: CYPHER encryption and decryption =====================
    # CYPHER
    # For the Journal Database
    # For the encryptionManager usage
    # Encrypts only the sensitive content (the journal text) of a File, leaving
    # plaintext metadata (name, entryType, entryNum, isFavorite, date_modified)
    # on the returned EncryptedFile so the storage tree can sort/display it
    # without decryption.
    def encryptFile(self, file, keyRecord: KeyRecord, privateKey) -> EncryptedFile:
        if (config.TEST_MODE): print(f"\n====== KeyManager.encryptFile ======")
        if (config.TEST_MODE): print(f"Encrypting file: {file.getName()} with key version: {keyRecord.getKeyVersion()}")

        dataKey = self.unwrapDataKey(keyRecord, privateKey)

        encryptedFile = EncryptedFile()
        encryptedFile.setName(file.getName())
        encryptedFile.setEntryType(file.getEntryType())
        encryptedFile.setEntryNum(file.getEntryNum())
        encryptedFile.setFavorite(file.getFavorite())
        encryptedFile.setDateModified(file.getDateModified())
        encryptedFile.setCyphertext(self.Cypher.encrypt(file.getData().encode("utf-8"), dataKey))
        encryptedFile.setKeyVersion(keyRecord.getKeyVersion())
        encryptedFile.setCreationTime(datetime.now())
        # ItemList metadata (id/position/timestamp -- NOT content, which is
        # already embedded in the just-encrypted data) travels alongside the
        # EncryptedFile so the caller can persist it unencrypted (see
        # Database.py's item_list column).
        encryptedFile.ItemList = list(file.ItemList)

        print(f"File encrypted: {encryptedFile.getName()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.encryptFile ======\n")
        return encryptedFile
    
    # CYPHER
    # KeyRecord Database will only store KeyRecord() and the UserID for said key.
    # Status indicates for the respective user whether the key is active or retired.
    # Many users will be using the same database, so UserID is necessary to distinguish between different users' keys.
    def decryptFile(self, encryptedFile: EncryptedFile, userPrivateKey, keyRecord: KeyRecord) -> File:
        if (config.TEST_MODE): print(f"\n====== KeyManager.decryptFile ======")
        if (config.TEST_MODE): print(f"Decrypting file: {encryptedFile.getName()} with key version: {keyRecord.getKeyVersion()}")

        dataKey = self.unwrapDataKey(keyRecord, userPrivateKey)

        # Decrypt the file
        try:
            plaintext = self.Cypher.decrypt(encryptedFile.getCyphertext(), dataKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to decrypt file: {encryptedFile.getName()} (wrong passphrase/key or tampered data)")
            if (config.TEST_MODE): print(f"====== End KeyManager.decryptFile ======\n")
            raise CorruptedEntryError(f"Failed to decrypt file: {encryptedFile.getName()} (wrong passphrase/key or tampered data)")

        file = File()
        file.setName(encryptedFile.getName())
        file.setEntryType(encryptedFile.getEntryType())
        file.setEntryNum(encryptedFile.getEntryNum())
        file.setFavorite(encryptedFile.getFavorite())
        file.setDateModified(encryptedFile.getDateModified())
        file.setData(plaintext.decode("utf-8"))
        # Carry over this entry's persisted identity -- if the caller later
        # re-encrypts this returned File, EncryptionManager.Encrypt needs
        # entryID/parentFolderID to know to UPDATE the existing row rather
        # than treat it as a brand-new one.
        file.setEntryID(encryptedFile.getEntryID())
        file.setUserID(encryptedFile.getUserID())
        file.setParentFolderID(encryptedFile.getParentFolderID())
        # encryptedFile.ItemList carries the unencrypted id/position/
        # timestamp metadata (see Database.py's item_list column) but no
        # content -- fill content back in now by parsing the just-decrypted
        # data's "(id): content" markers (see File.populateItemContentFromData).
        file.ItemList = list(encryptedFile.ItemList)
        file.populateItemContentFromData()

        print(f"File decrypted: {file.getName()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.decryptFile ======\n")
        return file
    
    # ===================== SECTION 2: RESET public key (AES symmetric key) =====================
    # For the KeyRecord database
    # Later to do: Ensure that the dataKey for encryption of the files has no duplicate
    # For the EncryptionManager usage

    # RESET(AES symmetric key) to encrypt files (requires user's private key)
    # Generates a new KeyRecord containing a unique (encrypted) data key and its associated metadata. 
    # Generating a new key implicitly retires whichever key was previously active (from self.previousKey)
    # Generating a new key (n) <=> Retiring previous key (n-1), iteratively
    # Every existing journal entry (in the journal DB) for the  user is also re-encrypted under the new key here. 
    def generateKeyRecord(self, user, journalDBAdapter=None) -> KeyRecord:
        if (config.TEST_MODE): print(f"\n====== KeyManager.generateKeyRecord ======")

        userPrivateKey = user.getPrivateKey()
        dataKey = self.Cypher.generateDataKey()

        # encryptKey = wrappedKey = Encrypt(wrappingKey, dataKey) + tag + nonce
        # DataKey is a symmetric AES key. 
        salt, encryptKey = self.Cypher.encryptDataKey(userPrivateKey, dataKey)
        version = 1 if self.key is None else self.key.getKeyVersion() + 1

        # Version is continuous, incrementing from the previous key if it exists.
        # Retiring it is implicit in generating a new one.
        self.previousKey = self.key
        if self.previousKey:
            if (config.TEST_MODE): print(f"Retiring previous key version: {self.previousKey.getKeyVersion()}")
            self.previousKey.setStatus(KeyStatus.RETIRED)

        self.key = KeyRecord(version, salt, encryptKey)
        print(f"Generated new key record, version: {self.key.getKeyVersion()}")

        # Re-encrypt existing journal entries under the new key, if requested
        # and there was actually a previous key to rotate away from.
        if self.previousKey is not None and journalDBAdapter is not None:
            oldDataKey = self.unwrapDataKey(self.previousKey, userPrivateKey)
            # dataKey (the new key's plaintext data key) is already in hand --
            # no need to unwrap self.key right after just having wrapped it.

            entries = journalDBAdapter.getAll(user.getUserID()) or []
            if (config.TEST_MODE): print(f"Re-encrypting {len(entries)} journal entries from key version {self.previousKey.getKeyVersion()} to {self.key.getKeyVersion()}")
            for entry in entries:
                try:
                    plaintext = self.Cypher.decrypt(entry.getCyphertext(), oldDataKey)
                except InvalidTag:
                    if (config.TEST_MODE): print(f"Failed to re-encrypt entry: {entry.getName()} (corrupted or wrong key)")
                    if (config.TEST_MODE): print(f"====== End KeyManager.generateKeyRecord ======\n")
                    raise CorruptedEntryError(f"Failed to re-encrypt entry: {entry.getName()} (corrupted or wrong key)")

                entry.setCyphertext(self.Cypher.encrypt(plaintext, dataKey))
                entry.setKeyVersion(self.key.getKeyVersion())
                journalDBAdapter.update(entry)
            if (config.TEST_MODE): print(f"Re-encryption complete.")

        if (config.TEST_MODE): print(f"====== End KeyManager.generateKeyRecord ======\n")
        return self.key

    # ===================== SECTION 3: CASES for Changing private key (raw symmetric key) =====================
    # CASE 1: See EncryptionManager for the corresponding usage scenarios and recovery paths.
    # Re-wraps the current key's dataKey under a wrapping key derived from the new passphrase. 
    def changePassphrase(self, user, oldPassphrase, newPassphrase, candidateAnswers: dict = None):
        if (config.TEST_MODE): print(f"\n====== KeyManager.changePassphrase ======")
        if (config.TEST_MODE): print(f"Changing passphrase for user: {user.getUserID()}")

        if user.getSecurityQuestions() and not self.verifySecurityAnswers(user, candidateAnswers or {}):
            if (config.TEST_MODE): print("Security question verification failed.")
            if (config.TEST_MODE): print(f"====== End KeyManager.changePassphrase ======\n")
            raise SecurityVerificationError()

        if self.key is not None:
            dataKey = self.unwrapDataKey(self.key, oldPassphrase)
            newSalt, newEncryptedKey = self.Cypher.encryptDataKey(newPassphrase, dataKey)
            self.key.setSalt(newSalt)
            self.key.setEncryptedKey(newEncryptedKey)
            print(f"Re-wrapped dataKey for key version: {self.key.getKeyVersion()}")

        user.setPrivateKey(newPassphrase)
        if (config.TEST_MODE): print(f"Passphrase changed for user: {user.getUserID()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.changePassphrase ======\n")
        return self.key

    # CASE 1.A+: Security question verification. See EncryptionManager for the corresponding usage scenarios and recovery paths.
    # Verifies a full set of candidate answers against the user's stored
    # security-question hashes (constant-time compare). If the user never
    # configured any security questions, this gate is simply not in effect.
    # All configured questions must be answered correctly.
    def verifySecurityAnswers(self, user, candidateAnswers: dict) -> bool:
        storedQuestions = user.getSecurityQuestions()
        for question, record in storedQuestions.items():
            candidate = candidateAnswers.get(question)
            if candidate is None:
                return False
            candidateHash = self.hashSecurityAnswer(candidate, record["salt"])
            if not hmac.compare_digest(candidateHash, record["answerHash"]):
                return False
        return True
    
    # CASE 1.B+: Recovery code (master key) setup. See EncryptionManager for the corresponding usage scenarios and recovery paths.
    # Generates a brand-new, high-entropy, one-time recovery code and wraps
    # the same dataKey (AES symmetric key) under it
    # Returns the updated KeyRecord (to persist) and the plaintext code (to display once).
    def generateMasterKey(self, user):
        if (config.TEST_MODE): print(f"\n====== KeyManager.generateMasterKey ======")
        if (config.TEST_MODE): print(f"Generating recovery code for user: {user.getUserID()}")

        if self.key is None:
            if (config.TEST_MODE): print("No key exists yet; generate a key before attaching a recovery code.")
            if (config.TEST_MODE): print(f"====== End KeyManager.generateMasterKey ======\n")
            raise CorruptedEntryError("No key exists yet; generate a key before attaching a recovery code.")

        dataKey = self.unwrapDataKey(self.key, user.getPrivateKey())
        recoveryCode = secrets.token_urlsafe(16)  # ~128 bits of entropy
        recoverySalt, recoveryEncryptedKey = self.Cypher.encryptDataKey(recoveryCode, dataKey)
        self.key.setRecoverySalt(recoverySalt)
        self.key.setRecoveryEncryptedKey(recoveryEncryptedKey)

        print(f"Recovery code generated for key version: {self.key.getKeyVersion()} [code redacted]")
        if (config.TEST_MODE): print(f"====== End KeyManager.generateMasterKey ======\n")
        return self.key, recoveryCode

    # CASE 2: See EncryptionManager.recoverWithCode for the corresponding usage scenario.
    # Recovers access using the one-time recovery code when the passphrase is lost
    # Returns the updated KeyRecord so the caller can persist it.
    def recoverWithMasterKey(self, user, recoveryCode, newPassphrase) -> KeyRecord:
        if (config.TEST_MODE): print(f"\n====== KeyManager.recoverWithMasterKey ======")
        if (config.TEST_MODE): print(f"Recovering access via recovery code for user: {user.getUserID()}")

        if self.key is None:
            if (config.TEST_MODE): print("No key exists to recover.")
            if (config.TEST_MODE): print(f"====== End KeyManager.recoverWithMasterKey ======\n")
            raise CorruptedEntryError("No key exists to recover.")

        dataKey = self.unwrapDataKeyWithRecoveryCode(self.key, recoveryCode)

        newSalt, newEncryptedKey = self.Cypher.encryptDataKey(newPassphrase, dataKey)
        self.key.setSalt(newSalt)
        self.key.setEncryptedKey(newEncryptedKey)

        # One-time use: invalidate the consumed recovery code.
        self.key.setRecoverySalt(None)
        self.key.setRecoveryEncryptedKey(None)

        user.setPrivateKey(newPassphrase)
        print(f"Access recovered and passphrase reset for user: {user.getUserID()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.recoverWithMasterKey ======\n")
        return self.key

    @staticmethod
    def _normalizeAnswer(answer: str) -> str:
        return answer.strip().lower()

    def hashSecurityAnswer(self, answer: str, salt: bytes) -> bytes:
        return self.Cypher.hashPrivateKey(salt, self._normalizeAnswer(answer))

    # Discards the in-memory key entirely (e.g. before provisioning a fresh
    # one in a wipe-and-restart recovery flow, where the old key is permanently
    # undecryptable anyway and should not be confused with a "current" key).
    def discardKey(self):
        if (config.TEST_MODE): print(f"\nDiscarding current key record: {self.key}")
        self.key = None
        self.previousKey = None

    # PRIVATE
    # Unwraps the dataKey stored (wrapped) in a KeyRecord using the user's private key, which will generate 
    # the wrapping key and then decrypt the encrypted dataKey to get the plaintext dataKey,
    # which will decrypt the EncryptedFile
    def unwrapDataKey(self, keyRecord: KeyRecord, userPrivateKey) -> bytes:
        if (config.TEST_MODE): print(f"\n====== KeyManager.unwrapDataKey ======")
        if (config.TEST_MODE): print(f"Unwrapping dataKey for key version: {keyRecord.getKeyVersion()}")
        wrappingKey = self.Cypher.generateWrappingKey(keyRecord.getSalt(), userPrivateKey)
        try:
            dataKey = self.Cypher.decrypt(keyRecord.getEncryptedKey(), wrappingKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to unwrap dataKey: wrong passphrase or corrupted key record.")
            if (config.TEST_MODE): print(f"====== End KeyManager.unwrapDataKey ======\n")
            raise CorruptedEntryError("Failed to unwrap dataKey: wrong passphrase or corrupted key record.")
        print(f"DataKey unwrapped: [{len(dataKey)} bytes]")
        if (config.TEST_MODE): print(f"====== End KeyManager.unwrapDataKey ======\n")
        return dataKey

    # Unwraps the SAME dataKey via the independent recovery-code envelope
    # instead of the passphrase envelope. Used when the passphrase is lost
    # but the one-time recovery code (saved by the user at generation time)
    # is still available.
    def unwrapDataKeyWithRecoveryCode(self, keyRecord: KeyRecord, recoveryCode) -> bytes:
        if (config.TEST_MODE): print(f"\n====== KeyManager.unwrapDataKeyWithRecoveryCode ======")
        if (config.TEST_MODE): print(f"Unwrapping dataKey via recovery code for key version: {keyRecord.getKeyVersion()}")
        if keyRecord.getRecoverySalt() is None or keyRecord.getRecoveryEncryptedKey() is None:
            if (config.TEST_MODE): print(f"No recovery code was ever generated for this key.")
            if (config.TEST_MODE): print(f"====== End KeyManager.unwrapDataKeyWithRecoveryCode ======\n")
            raise CorruptedEntryError("No recovery code was ever generated for this key.")
        wrappingKey = self.Cypher.generateWrappingKey(keyRecord.getRecoverySalt(), recoveryCode)
        try:
            dataKey = self.Cypher.decrypt(keyRecord.getRecoveryEncryptedKey(), wrappingKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to unwrap dataKey: wrong recovery code or corrupted key record.")
            if (config.TEST_MODE): print(f"====== End KeyManager.unwrapDataKeyWithRecoveryCode ======\n")
            raise CorruptedEntryError("Failed to unwrap dataKey: wrong recovery code or corrupted key record.")
        print(f"DataKey unwrapped via recovery code: [{len(dataKey)} bytes]")
        if (config.TEST_MODE): print(f"====== End KeyManager.unwrapDataKeyWithRecoveryCode ======\n")
        return dataKey

