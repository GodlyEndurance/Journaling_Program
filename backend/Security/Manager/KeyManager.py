'''
KeyManager.py

Manages encryption keys within the journaling program.

LOW manager (handles key operations at the lowest level)

'''
import os
import sys
import secrets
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

    '''
    Contracted Operations:
    Section 1: Encryption and Decryption of files via Cypher
        a. encryptFile(file, keyRecord: KeyRecord, privateKey)
        b. decryptFile(encryptedFile: EncryptedFile, keyRecord: KeyRecord, privateKey)
    Section 2: RESET public key (AES symmetric key)
        a. generateKeyRecord(user)
    Section 3: CASES for change symmetric Key
        a. generateSymmetricKey(user, supposedSymmetricKey)
        b. generateMasterKey(user)
        c. recoverWithMasterKey(user, recoveryCode)
    
        TODO: Reflect RQ13 within README.md of this directory
    '''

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
    def encryptFile(self, file, keyRecord: KeyRecord, symmetricKey) -> EncryptedFile:
        '''
        Purpose:
        1. Encrypt the sensitive content of a File using the provided key record and user's symmetric key.
        2. Have the EncryptedFile instance be the class that will be put into the journal database after encryption switch.
            (Creates the ability for the user to be unable to view their file in plaintext form, without their symmetric key.)

        Sequence of Operations:
        1. Unwrap the data key using the key record and private key.
        2. Populate the EncryptedFile with metadata and encrypted content.
        3. Return the EncryptedFile.
        '''


        ''' 1. Decrypt (unwrap) the encryptedKey using the user's symmetric key.. '''
        if (config.TEST_MODE): print(f"\n====== KeyManager.encryptFile ======")
        if (config.TEST_MODE): print(f"Encrypting file: {file.getName()} with key version: {keyRecord.getKeyVersion()}")

        actualKey = self.compareKeys(keyRecord, symmetricKey)   # keyRecord stores the encrypted dataKey

        ''' 2. Populate the EncryptedFile with metadata and encrypted content. '''
        encryptedFile = EncryptedFile()
        encryptedFile.setName(file.getName())
        encryptedFile.setEntryType(file.getEntryType())
        encryptedFile.setEntryNum(file.getEntryNum())
        encryptedFile.setFavorite(file.getFavorite())
        encryptedFile.setDateModified(file.getDateModified())
        encryptedFile.setCyphertext(self.Cypher.encrypt(file.getData().encode("utf-8"), actualKey))
        encryptedFile.setKeyVersion(keyRecord.getKeyVersion())
        encryptedFile.setCreationTime(datetime.now())
        # ItemList metadata (id/position/timestamp -- NOT content, which is
        # already embedded in the just-encrypted data) travels alongside the
        # EncryptedFile so the caller can persist it unencrypted (see
        # Database.py's item_list column).
        encryptedFile.ItemList = list(file.ItemList)

        ''' 3. Return the EncryptedFile. '''
        print(f"File encrypted: {encryptedFile.getName()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.encryptFile ======\n")
        return encryptedFile
    
    # CYPHER
    # KeyRecord Database will only store KeyRecord() and the username for said key.
    # Status indicates for the respective user whether the key is active or retired.
    # Many users will be using the same database, so the username is necessary to distinguish between different users' keys.
    def decryptFile(self, encryptedFile: EncryptedFile, userSymmetricKey, keyRecord: KeyRecord) -> File:
        '''
        Purpose:
        1. Decrypt the encrypted file using the user's symmetric key and the key record.
        2. Have the File instance be the class that will be put into the journal database after decryption switch. 
            (Creates the ability to  allow the user to see their file in plaintext form)

        Sequence of Operations:
        1. Unwrap the data key from the key record using the user's symmetric key.
        2. Decrypt the file's ciphertext using the unwrapped data key.
        3. Populate a File instance with the decrypted content and metadata.
        4. Return the File instance.
        '''

        ''' 1. Decrypt (unwrap) the encryptedKey, using the user's symmetric key. '''
        if (config.TEST_MODE): print(f"\n====== KeyManager.decryptFile ======")
        if (config.TEST_MODE): print(f"Decrypting file: {encryptedFile.getName()} with key version: {keyRecord.getKeyVersion()}")

        actualKey = self.compareKeys(keyRecord, userSymmetricKey)   # keyRecord stores the encrypted dataKey

        ''' 2. Decrypt the file's ciphertext using the plaintext data key. '''
        # Decrypt the file
        try:
            plaintext = self.Cypher.decrypt(encryptedFile.getCyphertext(), actualKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to decrypt file: {encryptedFile.getName()} (wrong passphrase/key or tampered data)")
            if (config.TEST_MODE): print(f"====== End KeyManager.decryptFile ======\n")
            raise CorruptedEntryError(f"Failed to decrypt file: {encryptedFile.getName()} (wrong passphrase/key or tampered data)")

        ''' 3. Populate a File instance with the decrypted content and metadata. '''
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
        file.setUsername(encryptedFile.getUsername())
        file.setParentFolderID(encryptedFile.getParentFolderID())
        # encryptedFile.ItemList carries the unencrypted id/position/
        # timestamp metadata (see Database.py's item_list column) but no
        # content -- fill content back in now by parsing the just-decrypted
        # data's "(id): content" markers (see File.populateItemContentFromData).
        file.ItemList = list(encryptedFile.ItemList)
        file.populateItemContentFromData()

        ''' 4. Return the populated, plaintext File instance. '''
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
        '''
        Purpose:
        1. Generate a new key record for the user and persist it in the key record database.

        Sequence of Operations:
        1. Generate a new data key.
        2. Encrypt the data key with the user's private key. Reflect new version in the key record.
        3. Retire the previous key if it exists in the cache. (more faster than retrieving from DB)
        4. Create a new key record with the encrypted data key and associated metadata.
        5. Re-encrypt existing journal entries under the new key if a journalDBAdapter is provided.
        6. Return the new key record.
        '''

        ''' 1. Generate a new data key. '''
        if (config.TEST_MODE): print(f"\n====== KeyManager.generateKeyRecord ======")

        userSymmetricKey = user.getPrivateKey()
        dataKey = self.Cypher.generateDataKey()

        ''' 2. Encrypt the data key with the user's symmetric key (makes the wrapping key and encrypts the dataKey). '''
        # encryptKey = wrappedKey = Encrypt(wrappingKey, dataKey) + tag + nonce
        # DataKey is a symmetric AES key. 
        salt, encryptedKey = self.Cypher.encryptDataKey(userSymmetricKey, dataKey)

        '''TODO: Reflect the actual version of the key in the key record DB.'''
        version = 1 if self.key is None else self.key.getKeyVersion() + 1


        ''' 3. Retire the previous key if it exists in the cache. '''
        # Version is continuous, incrementing from the previous key if it exists.
        # Retiring it is implicit in generating a new one.
        self.previousKey = self.key
        if self.previousKey:
            if (config.TEST_MODE): print(f"Retiring previous key version: {self.previousKey.getKeyVersion()}")
            self.previousKey.setStatus(KeyStatus.RETIRED)

        ''' 4. Create a KeyRecord instance with the encrypted dataKey and associated metadata. '''
        self.key = KeyRecord(version, salt, encryptedKey)
        print(f"Generated new key record, version: {self.key.getKeyVersion()}")

        ''' 5. Re-encrypt existing journal entries under the new key if a journalDBAdapter is provided. '''
        # Re-encrypt existing journal entries under the new key, if requested
        # and there was actually a previous key to rotate away from.
        if self.previousKey is not None and journalDBAdapter is not None:
            oldDataKey = self.compareKeys(self.previousKey, userSymmetricKey)
            # dataKey (the new key's plaintext data key) is already in hand --
            # no need to unwrap self.key right after just having wrapped it.

            entries = journalDBAdapter.getAll(user.getUsername()) or []
            if (config.TEST_MODE): print(f"Re-encrypting {len(entries)} journal entries from key version {self.previousKey.getKeyVersion()} to {self.key.getKeyVersion()}")

            for entry in entries:
                try:
                    plaintext = self.Cypher.decrypt(entry.getCyphertext(), oldDataKey)  # decrypt with old dataKey to allow for re-encryption with new key
                except InvalidTag:
                    if (config.TEST_MODE): print(f"Failed to re-encrypt entry: {entry.getName()} (corrupted or wrong key)")
                    if (config.TEST_MODE): print(f"====== End KeyManager.generateKeyRecord ======\n")
                    raise CorruptedEntryError(f"Failed to re-encrypt entry: {entry.getName()} (corrupted or wrong key)")

                # Update the entry with new KeyRecord information (file's cyphertext and key version)
                # Re-encrypt with the NEW key's plaintext dataKey (an AES key),
                # not the raw passphrase string -- decryptFile unwraps the
                # dataKey from the KeyRecord, so entries must be sealed with it.
                entry.setCyphertext(self.Cypher.encrypt(plaintext, dataKey))
                entry.setKeyVersion(self.key.getKeyVersion())
                journalDBAdapter.update(entry)
            if (config.TEST_MODE): print(f"Re-encryption complete.")

        ''' 6. Return the new key record. '''
        if (config.TEST_MODE): print(f"====== End KeyManager.generateKeyRecord ======\n")
        return self.key

    # ===================== SECTION 3: CASES for Changing private key (raw symmetric key) =====================
    # Generates a brand-new, high-entropy passphrase (same entropy/mechanism
    # as the recovery code) instead of requiring the user to choose one. The
    # caller is responsible for showing it to the user exactly once.
    def generateNewSymmetricKey(self) -> str:
        return secrets.token_urlsafe(16)  # ~128 bits of entropy

    # CASE 1: See EncryptionManager for the corresponding usage scenarios and recovery paths.
    # If supposedSymmetricKey matches the actual key, wrap the actualKey with a new salt and new symmetricKey
    def generateSymmetricKey(self, user, supposedSymmetricKey):
        if (config.TEST_MODE): print(f"\n====== KeyManager.generateSymmetricKey ======")
        if (config.TEST_MODE): print(f"Changing passphrase for user: {user.getUsername()}")

        newSymmetricKey = self.generateNewSymmetricKey()

        if self.key is not None:
            actualKey = self.compareKeys(self.key, supposedSymmetricKey)
            newSalt, newEncryptedKey = self.Cypher.encryptDataKey(newSymmetricKey, actualKey)
            self.key.setSalt(newSalt)
            self.key.setEncryptedKey(newEncryptedKey)
            print(f"Re-wrapped dataKey for key version: {self.key.getKeyVersion()}")

        user.setPrivateKey(newSymmetricKey)
        if (config.TEST_MODE): print(f"Passphrase changed for user: {user.getUsername()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.generateSymmetricKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return self.key, newSymmetricKey

    # CASE 1.B+: Recovery code (master key) setup. See EncryptionManager for the corresponding usage scenarios and recovery paths.
    # Generates a brand-new, high-entropy, one-time recovery code and wraps
    # the same dataKey (AES symmetric key) under it
    # Returns the updated KeyRecord (to persist) and the plaintext code (to display once).
    def generateMasterKey(self, user):
        if (config.TEST_MODE): print(f"\n====== KeyManager.generateMasterKey ======")
        if (config.TEST_MODE): print(f"Generating recovery code for user: {user.getUsername()}")

        if self.key is None:
            if (config.TEST_MODE): print("No key exists yet; generate a key before attaching a recovery code.")
            if (config.TEST_MODE): print(f"====== End KeyManager.generateMasterKey ======\n")
            raise CorruptedEntryError("No key exists yet; generate a key before attaching a recovery code.")

        actualKey = self.compareKeys(self.key, user.getPrivateKey())
        recoveryCode = secrets.token_urlsafe(16)  # ~128 bits of entropy
        recoverySalt, recoveryEncryptedKey = self.Cypher.encryptDataKey(recoveryCode, actualKey)
        self.key.setRecoverySalt(recoverySalt)
        self.key.setRecoveryEncryptedKey(recoveryEncryptedKey)

        print(f"Recovery code generated for key version: {self.key.getKeyVersion()} [code redacted]")
        if (config.TEST_MODE): print(f"====== End KeyManager.generateMasterKey ======\n")
        return self.key, recoveryCode

    # CASE 2: See EncryptionManager.recoverWithCode for the corresponding usage scenario.
    # Recovers access using the one-time recovery code when the passphrase is lost.
    # Returns the updated KeyRecord (to persist) and the new plaintext passphrase (to display once).
    def recoverWithMasterKey(self, user, recoveryCode) -> tuple:
        if (config.TEST_MODE): print(f"\n====== KeyManager.recoverWithMasterKey ======")
        if (config.TEST_MODE): print(f"Recovering access via recovery code for user: {user.getUsername()}")

        if self.key is None:
            if (config.TEST_MODE): print("No key exists to recover.")
            if (config.TEST_MODE): print(f"====== End KeyManager.recoverWithMasterKey ======\n")
            raise CorruptedEntryError("No key exists to recover.")

        actualKey = self.compareRecoveryCodes(self.key, recoveryCode)

        newSymmetricKey = self.generateNewSymmetricKey()
        newSalt, newEncryptedKey = self.Cypher.encryptDataKey(newSymmetricKey, actualKey)
        self.key.setSalt(newSalt)
        self.key.setEncryptedKey(newEncryptedKey)

        # One-time use: invalidate the consumed recovery code.
        self.key.setRecoverySalt(None)
        self.key.setRecoveryEncryptedKey(None)

        user.setPrivateKey(newSymmetricKey)
        print(f"Access recovered and passphrase reset for user: {user.getUsername()}")
        if (config.TEST_MODE): print(f"====== End KeyManager.recoverWithMasterKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return self.key, newSymmetricKey

    # Discards the in-memory key entirely (e.g. before provisioning a fresh
    # one in a wipe-and-restart recovery flow, where the old key is permanently
    # undecryptable anyway and should not be confused with a "current" key).
    def discardKey(self):
        if (config.TEST_MODE): print(f"\nDiscarding current key record: {self.key}")
        self.key = None
        self.previousKey = None

    # PRIVATE
    # Unwraps the dataKey stored (wrapped) in a KeyRecord using the user's symmetric key, which will generate 
    # the wrapping key and then decrypt the encrypted dataKey to get the plaintext dataKey,
    # which will decrypt the EncryptedFile
    def compareKeys(self, keyRecord: KeyRecord, userSymmetricKey) -> bytes:
        if (config.TEST_MODE): print(f"\n====== KeyManager.compareKeys ======")
        if (config.TEST_MODE): print(f"Comparing keys for key version: {keyRecord.getKeyVersion()}")
        wrappingKey = self.Cypher.generateWrappingKey(keyRecord.getSalt(), userSymmetricKey)
        try:
            actualKey = self.Cypher.decrypt(keyRecord.getEncryptedKey(), wrappingKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to unwrap encryptedKey: wrong symmetric key or corrupted key record.")
            if (config.TEST_MODE): print(f"====== End KeyManager.compareKeys ======\n")
            raise CorruptedEntryError("Failed to unwrap encryptedKey: wrong symmetric key or corrupted key record.")
        print(f"EncryptedKey unwrapped: [{len(actualKey)} bytes]")
        if (config.TEST_MODE): print(f"====== End KeyManager.compareKeys ======\n")
        return actualKey

    # Unwraps the SAME dataKey via the independent recovery-code envelope
    # instead of the passphrase envelope. Used when the passphrase is lost
    # but the one-time recovery code (saved by the user at generation time)
    # is still available.
    def compareRecoveryCodes(self, keyRecord: KeyRecord, recoveryCode) -> bytes:
        if (config.TEST_MODE): print(f"\n====== KeyManager.compareRecoveryCodes ======")
        if (config.TEST_MODE): print(f"Comparing dataKey via recovery code for key version: {keyRecord.getKeyVersion()}")
        if keyRecord.getRecoverySalt() is None or keyRecord.getRecoveryEncryptedKey() is None:
            if (config.TEST_MODE): print(f"No recovery code was ever generated for this key.")
            if (config.TEST_MODE): print(f"====== End KeyManager.compareRecoveryCodes ======\n")
            raise CorruptedEntryError("No recovery code was ever generated for this key.")
        wrappingKey = self.Cypher.generateWrappingKey(keyRecord.getRecoverySalt(), recoveryCode)
        try:
            actualKey = self.Cypher.decrypt(keyRecord.getRecoveryEncryptedKey(), wrappingKey)
        except InvalidTag:
            if (config.TEST_MODE): print(f"Failed to unwrap encryptedKey: wrong recovery code or corrupted key record.")
            if (config.TEST_MODE): print(f"====== End KeyManager.compareRecoveryCodes ======\n")
            raise CorruptedEntryError("Failed to unwrap encryptedKey: wrong recovery code or corrupted key record.")
        print(f"EncryptedKey unwrapped via recovery code: [{len(actualKey)} bytes]")
        if (config.TEST_MODE): print(f"====== End KeyManager.compareRecoveryCodes ======\n")
        return actualKey

