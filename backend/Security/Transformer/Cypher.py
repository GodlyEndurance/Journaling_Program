'''
Cypher.py
Manages encryption and decryption operations within the journaling program.

The actual place where encryption and decryption operations take place.
'''

# PREPROCESSING DIRECTIVES
import os
import sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from argon2.low_level import hash_secret_raw, Type

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config

# PROGRAM

class Cypher():
    def __init__(self):
        self.NONCE_SIZE = 12  # 12 bytes for AES-GCM nonce
        self.SALT_SIZE = 16  # 16 bytes for salt
        self.KEY_SIZE = 32  # 32 bytes for AES-256 key

    '''
    Contracted Operations:
    Section 1: CYPHER encryption and decryption
        a. encrypt(plaintext: bytes, key: bytes, aad: bytes | None = None) -> bytes
        b. decrypt(data: bytes, key: bytes, aad: bytes | None = None) -> bytes
    Section 2: Generating Cryptographic Keys
        a. generateSalt() -> bytes
        b. generateWrappingKey(salt: bytes, symmetricKey: bytes) -> bytes
        c. generateDataKey() -> bytes
    

    Private operations:
        a. encryptDataKey
        b. hashTransformSymmetricKey_salt
        c. convert to str
    '''

    # ===================== SECTION 1: CYPHER encryption and decryption =====================
    # cypher: AES-256 GCM library
    # Plaintext/key bytes are never printed, even in TEST_MODE, since this is
    # the exact material encryption exists to protect. Only lengths are logged.
    # For encrypting datakey and File, separately
    def encrypt(self, plaintext: bytes, key: bytes, aad: bytes | None = None) -> bytes:
        '''
        Purpose:
        1. Encrypt file
        2. Encrypt dataKey

        Sequence of Operations:
        1. Generate a new nonce.
        2. Encrypt the plaintext using AES-GCM with the provided key and AAD.
        3. Concatenate the nonce and the encrypted data with the tag.
        4. Return the result.
        '''

        ''' 1. Generate a new nonce. '''
        if (config.TEST_MODE): print(f"\nEncrypting: [{len(plaintext)} bytes of plaintext]")
        nonce = os.urandom(self.NONCE_SIZE)                      # new nonce every call

        ''' 2. Encrypt the plaintext using AES-GCM with the provided key and AAD. '''
        encryptedKey_Tag = AESGCM(key).encrypt(nonce, plaintext, aad)   # encrypted data + tag

        ''' 3. Concatenate the nonce and the encrypted data with the tag. '''
        result = nonce + encryptedKey_Tag
        print(f"Encryption complete: [{len(result)} bytes of ciphertext]")

        ''' 4. Return the result. '''
        return result

    def decrypt(self, data: bytes, key: bytes, aad: bytes | None = None) -> bytes:
        ''' 
        Purpose:
        1. Decrypt file
        2. Decrypt dataKey
        
        Sequence of Operations:
        1. Extract the nonce from the beginning of the data.
        2. Decrypt the encrypted data using AES-GCM with the provided key and AAD.
        3. Return the plaintext.
        '''

        ''' 1. Extract the nonce from the beginning of the data. '''
        if (config.TEST_MODE): print(f"\nDecrypting: [{len(data)} bytes of ciphertext]")
        nonce = data[:self.NONCE_SIZE]
        encryptedKey_Tag = data[self.NONCE_SIZE:]

        ''' 2. Decrypt the encrypted data using AES-GCM with the provided key and AAD. '''
        plaintext = AESGCM(key).decrypt(nonce, encryptedKey_Tag, aad)

        ''' 3. Return the plaintext. '''
        print(f"Decryption complete: [{len(plaintext)} bytes of plaintext]")
        return plaintext

    # ===================== SECTION 2: Generating Cryptographic Keys =====================
    # To be used with User's raw symmetric key for generateWrappingKey (1)
    def generateSalt(self) -> bytes:
        salt = os.urandom(self.SALT_SIZE)
        print(f"\nGenerated salt: [{len(salt)} bytes]")
        return salt

    # Transform private key with a salt using Argon2id to generate a wrapping key (2)
    # The hash is invertible, so that only the holder of the correct private key phrase can derive the wrapping key and decrypt the dataKey.
    def generateWrappingKey(self, salt, symmetricKey) -> bytes:
        if (config.TEST_MODE): print(f"\nGenerating wrapping key from passphrase: [redacted] and salt: [{len(salt)} bytes]")
        wrappingKey = self.hashTransformSymmetricKey_salt(salt, symmetricKey)
        print(f"Wrapping key generated: [{len(wrappingKey)} bytes]")
        return wrappingKey

    # To be used with wrappingKey for keyManager.encryptDataKey to encrypt this data key (or AES symmetric key) (3)
    def generateDataKey(self) -> bytes:
        dataKey = os.urandom(self.KEY_SIZE)
        print(f"\nGenerated data key: [{len(dataKey)} bytes]")
        return dataKey

    # Cypher.Section 2 (4) 
    # Envelope encryption: the dataKey is encrypted (wrapped) with a key derived from the user's symmetric key.
    # The reason why you would want to encrypt the dataKey (the encryption/decryption key) is because the attacker Eve
    # can gain access to the encrypted file but cannot decrypt the encrypted dataKey (and read the file),
    # for she would need the plaintext dataKey / AES symmetric key.
    # Returns (for keyRecordDB) salt, wrappedKey
    def encryptDataKey(self, userSymmetricKey, dataKey: bytes) -> bytes:
        '''
        Purpose:
        Transform the user's symmetric key into a secure hash using the provided salt and derive a wrapping key from it (Argon2id).


        Sequence of Operations:
        1. Generate a random salt.
        2. Derive a wrapping key from the user's symmetric key and the salt.
        3. Encrypt the dataKey using the wrapping key.
        4. Return the salt and the wrapped (encrypted) dataKey.
        '''

        ''' 1. Generate a random salt. '''
        if (config.TEST_MODE): print(f"\nEncrypting dataKey: [{len(dataKey)} bytes]")
        # Generate WrappingKey
        salt = self.generateSalt()

        ''' 2. Derive a wrapping key from the user's symmetric key and the salt. '''
        wrappingKey = self.generateWrappingKey(salt, userSymmetricKey)

        ''' 3. Encrypt the dataKey using the wrapping key. '''
        # Generate wrappedKey
        # encryptKey = wrappedKey = Encrypt(wrappingKey, dataKey) + tag + nonce
        encryptKey = self.encrypt(dataKey, wrappingKey)

        ''' 4. Return the salt and the wrapped (encrypted) dataKey. '''
        print(f"DataKey encrypted (wrapped): [{len(encryptKey)} bytes]")
        return salt, encryptKey

    # PRIVATE
    def hashTransformSymmetricKey_salt(self, salt, symmetricKey) -> bytes:
        '''
        Purpose:
        1. Transform the user's symmetric key into a secure hash using the provided salt and derive a wrapping key from it (Argon2id).

        Used By: generateWrappingKey

        Sequence of Operations:
        1. Encode the symmetric key as UTF-8. Apply the Argon2id hash function with the given salt and parameters to derive a wrapping key (hash).
        2. Return the resulting wrapping key (hash).
        '''

        ''' 1. Encode the symmetric key as UTF-8. 
            Apply the Argon2id hash function with the given salt and parameters to derive a wrapping key. '''
        if (config.TEST_MODE): print(f"\nTransforming symmetric key: [redacted] with salt: [{len(salt)} bytes]")
        key = hash_secret_raw(
            secret=self._asStr(symmetricKey).encode("utf-8"),
            salt=salt,
            time_cost=3,          # iterations
            memory_cost=65536,    # 64 MiB, in KiB
            parallelism=4,
            hash_len=self.KEY_SIZE,
            type=Type.ID,         # Argon2id hash function
        )

        ''' 2. Return the resulting wrapping key. '''
        print(f"Symmetric key transformed: [{len(key)} bytes]")
        return key

    # Normalize a passphrase to str, since hashPrivateKey encodes it internally.
    @staticmethod
    def _asStr(phrase) -> str:
        ''' Used by: hashTransformSymmetricKey_salt'''
        return phrase.decode("utf-8") if isinstance(phrase, bytes) else phrase

