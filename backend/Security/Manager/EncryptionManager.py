'''
EncryptionManager.py
Handles encryption and decryption of data within the journaling program.


TOP manager (Decides whether to encrypt/decrypt file OR reset symmetric key)
'''
import os
import sys
import secrets
import smtplib
import hmac
from datetime import datetime, timedelta
from email.message import EmailMessage

from KeyManager import KeyManager, SecurityVerificationError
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


    '''
    Contracted Operations:
    Section 1: encryption and decryption of file through Cypher (CYPHER-related)
        a. EncryptFile(file: File, user: User, parentFolderID: str | None = None) (TODO: Reflect EncryptFile method name to all files dependent on function)
        b. DecryptFile(file: File, user: User, parentFolderID: str | None = None) (TODO: Reflect DecryptFile method name to all files dependent on function)

    Section 2: Generating encryption keys through KeyManager (Pre-conditions: KEY RESET) (KEY GENERATION)
        a. generateKey(user) (TODO: Reflect generateKey method name to all files dependent on function)
    Section 3: Resetting symmetric key through KeyManager (KEY RESET)
        a. knowResetPrivateKey(user, currentSymmetricKey, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None)
            a1. setupSecurityQuestions(user, questionAnswers: dict)
            a2. generateRecoveryCode(user)
            a3. sendEmailVerificationCode(user)
            a4. setupPhoneVerification(user, phoneNumber: str)
        b. recoverResetPrivateKey(user, recoveryCode, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None)
        c. Reprovision(user, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None)
        
    TODO: Reflect RQ13 within README.md of this directory

    Assistant Operations:
    Section 0: Ensuring key is loaded
        a. _ensureKeyLoaded(user)

    '''

    # ===================== SECTION 0: Ensuring key is loaded =====================

    # self.kM.key only lives in memory for this process's lifetime -- a
    # fresh process (e.g. a new CLI invocation) has no way to know a user's
    # key already exists in keyrecord_db otherwise. Called before any
    # operation that reads/rotates/re-wraps self.kM.key, so those operations
    # behave the same whether or not this is the process that originally
    # generated the key.
    def _ensureKeyLoaded(self, user):
        if self.kM.getKeyRecord() is None:
            existingKey = self.keyRecordDBAdapter.getCurrent(user.getUsername())
            if existingKey is not None:
                self.kM.setKeyRecord(existingKey)

    # ===================== SECTION 1: CYPHER encryption and decryption (always: update(keyRecordDB, journalDB)) =====================
    # CYPHER
    # RQ: If a file is encrypted, every previous file should be encrypted with the same key version to maintain consistency.
    # This allows the user to decrypt all previous entries easily, without having to manage multiple key versions manually.
    # Encrypt the file to be stored in the Journal DB
    # User: getPrivateKey() and for decrypt()
    def Encrypt(self, file: File, user: User, parentFolderID: str = None):
        '''
        Purpose: 
        1. Encrypt file and put into the journal database.
        2. Ensure the file is encrypted with the current key version, reflecting any changes in the symmetric key.

        Sequence of Operations:
        1. Ensures the user's key is loaded into memory.
        2. If no key exists, generates a new encryption key for the user.
        3. Decrypts the file if it is already encrypted to obtain the original content.
            * This reflects the change in the symmetric key, ensuring that the file is always encrypted with the current key version.
        4. Encrypts the file using the current key.
        5. 
        6. Updates the journal database with the encrypted file.
        '''


        ''' 1. Ensure the user's key is loaded into memory. '''
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.Encrypt ======")
        self._ensureKeyLoaded(user)
        if self.kM.getKeyRecord() is None:
            # kM gets its "Key" set, to allow for .getKeyRecord() to work correctly.
            self.generateEncryptKey(user)

        ''' 2. If no key exists, generate a new encryption key for the user. '''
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

        
        ''' 3. Decrypt the file if it is already encrypted to obtain the original content. '''
        # If you are to re-encrypt, first decrypt the file to get its original content.
        # This ensures that if the attacker Eve has access to the user account, 
        # and Eve wants to re-encrypt the file, they will not be able to do so without presenting the information
        # that only the legitimate user can provide, namely the private key phrase.
        if (isinstance(file, EncryptedFile)):
            decryptedFile = self.Decrypt(file, user)
            file = decryptedFile

        ''' 4. Encrypt the file using the current key. '''
        encryptedFile = self.kM.encryptFile(file, self.kM.getKeyRecord(), user.getPrivateKey())
        encryptedFile.setUsername(user.getUsername())

        ''' 5. Set up the ID for the encrypted file for its place/position in the journal database.'''
        if existingEntryID is not None:
            encryptedFile.setEntryID(existingEntryID)
            encryptedFile.setParentFolderID(existingParentFolderID)
            self.journalDBAdapter.update(encryptedFile)
        else:
            ''' 6. Updates the journal database with the encrypted file. '''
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
    # User: getUsername() and getPrivateKey()
    def Decrypt(self, encryptedFile: EncryptedFile, user: User) -> File:

        ''' Sequence of Operations:
        1. Checks whether keyRecord is in the cache
        2. If not (1), then retrieve the key record from the database.
        3. Decrypt the file using the user's private key and the key record.
        '''

        ''' 1. Check whether the key record is in the cache. '''
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.Decrypt ======")
        keyRecord = self.kM.getKeyRecord()

        ''' 2. If not in cache, retrieve the key record from the database. '''
        if keyRecord is None:
            keyRecord = self.keyRecordDBAdapter.get(user.getUsername(), encryptedFile.getKeyVersion())

        ''' 3. Decrypt the file using the user's symmetric key and the key record. '''
        decryptedFile = self.kM.decryptFile(encryptedFile, user.getPrivateKey(), keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.Decrypt ======\n")
        return decryptedFile

    # UpdateJournalDB() is removed, in favor of generateKeyRecord() which now handles re-encryption of all journal entries.

    # ===================== SECTION 2: RESET public key (AES symmetric key) =====================
    # RESET(AES symmetric key) to encrypt files (requires user's private key)
    # Done when a new encryption key needs to be generated for the user 
    # Triggers all existing journal entries to be re-encrypted under the new key.
    def generateEncryptKey(self, user):
        '''
        Purpose:
        1. Generate a new encryption key for the user and persist it in the **keyRecord DB**.
        2. Create a new symmetric key

        Sequence of Operations:
        1. Ensure the user's key is loaded.
        2. Generate a new key record for the user (and update all existing journal entries with the new symmetric key).
            TODO: Reflect the actual version of the key in the key record DB.
        3. Persist the new key record in the database.
            TODO: Ensuring that all previous keys have a column indicating their status (RETIRED) in the key record database.

        4. If there was a previous key, mark it as retired in the database.
        5. Return the new key record.
        '''

        ''' 1. Ensure the user's key is loaded. '''
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.generateEncryptKey ======")
        self._ensureKeyLoaded(user)

        ''' 2. Generate a new key record for the user (and update all existing journal entries with the new symmetricKey) '''
        keyRecord = self.kM.generateKeyRecord(user, self.journalDBAdapter)
        keyRecord.setUsername(user.getUsername())

        ''' TODO: Reflect the actual version of the key in the key record DB. '''

        ''' #placeholder: keyRecord.setKeyVersion(getKeyVersionFromDB(user.getUsername()))''' 
        
        ''' 3. Persist the new key record in the database. '''
        ''' TODO: Ensuring that all previous keys have a column indicating their status (RETIRED) in the key record database. '''

        ''' #placeholder:
        for key in self.keyRecordDBAdapter.getAll(user.getUsername()) or []:
            retire all keys

        (Update): If (section 3, case 3) applies, all previous keys should be deleted from the key record database before adding the new key record.
        endEncryptKey(...)
        '''
        self.keyRecordDBAdapter.add(keyRecord)
            
        ''' 4. If there was a previous key, mark it as retired in the database. '''
        if self.kM.previousKey is not None:
            # Persist the old key's RETIRED status too -- it stays in
            # KeyRecordDB (not deleted) so it can't be confused with the
            # active key, but also can't be reused by anyone who obtains it.
            self.keyRecordDBAdapter.update(self.kM.previousKey)

        ''' 5. Return the new key record. '''
        if (config.TEST_MODE): print(f"====== End EncryptionManager.generateEncryptKey ======\n")
        return keyRecord

    def endEncryptKey(self, user):
        '''
        Purpose:
        1. Intended (for Section 3, case 3) to delete all previous keys associated with the user from the key record database.
        2. Intended to delete all files encrypted with most recent keys to ensure data security (iterative process for making new keys (and retiring past ones); 
            hence, it is the most recent key).
        '''
        pass

    # ===================== SECTION 3: HELP DESK OPERATIONS (to reset private key) =====================

    EMAIL_CODE_TTL_MINUTES = 10

    # For Cases 1-3:
    # Generates a 6-digit one-time code, stores only its salted hash (plus
    # expiry) on the user, and emails the plaintext code via SMTP -- the code
    # itself is never returned, logged, or stored in plaintext.
    def sendEmailVerificationCode(self, user):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.sendEmailVerificationCode ======")
        code = self._generateAndStoreEmailCode(user)
        self._sendEmail(
            to=user.getEmail(),
            subject="Your verification code",
            body=f"Your verification code is: {code}\nThis code expires in {self.EMAIL_CODE_TTL_MINUTES} minutes.",
        )
        if (config.TEST_MODE): print(f"====== End EncryptionManager.sendEmailVerificationCode ======\n")

    # Split out from sendEmailVerificationCode so tests can set up a known
    # code without needing real SMTP/network access.
    def _generateAndStoreEmailCode(self, user) -> str:
        code = f"{secrets.randbelow(1_000_000):06d}"  # 6-digit numeric OTP, ~20 bits of entropy
        salt = self.kM.Cypher.generateSalt()
        codeHash = self.kM.Cypher.generateWrappingKey(salt, code)
        expiresAt = datetime.now() + timedelta(minutes=self.EMAIL_CODE_TTL_MINUTES)
        user.setEmailVerificationCode(salt, codeHash, expiresAt)
        return code

    def _sendEmail(self, to: str, subject: str, body: str):
        host = os.environ.get("SMTP_HOST")
        username = os.environ.get("SMTP_USERNAME")
        password = os.environ.get("SMTP_PASSWORD")
        if not host or not username or not password:
            raise RuntimeError(
                "SMTP_HOST/SMTP_USERNAME/SMTP_PASSWORD must be set (see backend/.env.example) "
                "to send email verification codes."
            )
        port = int(os.environ.get("SMTP_PORT", "587"))
        fromAddress = os.environ.get("SMTP_FROM_ADDRESS", username)
        useTLS = os.environ.get("SMTP_USE_TLS", "true").strip().lower() == "true"

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = fromAddress
        message["To"] = to
        message.set_content(body)

        with smtplib.SMTP(host, port) as server:
            if useTLS:
                server.starttls()
            server.login(username, password)
            server.send_message(message)

    # Verifies the candidate code against the hash stored by
    # sendEmailVerificationCode. One-time use (consumed on any check once
    # expired, or on a successful match) -- like the recovery code.
    def emailVerification(self, user, emailCode: str) -> bool:
        record = user.getEmailVerificationCode()
        if record is None:
            return False
        if datetime.now() > record["expiresAt"]:
            user.clearEmailVerificationCode()
            return False
        candidateHash = self.kM.Cypher.generateWrappingKey(record["salt"], emailCode or "")
        if not hmac.compare_digest(candidateHash, record["codeHash"]):
            return False
        user.clearEmailVerificationCode()
        return True

    def phoneVerification(self, user, phoneNumber: str) -> bool:
        pass

    def securityQuestionsVerification(self, user, questionAnswers: dict) -> bool:
        # Security questions are no longer KeyManager's concern -- HelpDesk
        # owns their hashing/storage (setupSecurityQuestions) and verification.
        return self.hD.verifySecurityAnswers(user, questionAnswers)

    # Combined identity gate used by all 3 reset cases: email verification is
    # always required, plus at least one of security questions or phone.
    def verifyIdentity(self, user, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None) -> bool:
        return self.emailVerification(user, emailCode) and (
            self.securityQuestionsVerification(user, questionAnswers) or
            self.phoneVerification(user, phoneNumber)
        )

    # Case 1: Helpdesk still needs to authenticate the user for resetting the private key
    def knowResetPrivateKey(self, user, currentSymmetricKey, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None):
        # if the symmetric key is changed, the "public" key will also change accordingly.
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.knowResetPrivateKey ======")

        if not self.verifyIdentity(user, emailCode, questionAnswers, phoneNumber):
            raise SecurityVerificationError()

        self._ensureKeyLoaded(user)

        keyRecord, newSymmetricKey = self.hD.knowResetPrivateKey(user, currentSymmetricKey)

        if keyRecord is not None:
            # Persist the re-wrapped key (same keyVersion, new salt/encryptedKey)
            # so KeyRecordDB reflects the passphrase change.
            self.keyRecordDBAdapter.update(keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.knowResetPrivateKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return keyRecord, newSymmetricKey

    # For setting up or changing security questions. If you forget your security questions, 
    # you will have to reset them via the privateKey or recovery code. If you forget both of them,
    # case 3 will apply as the last resort to reset the security questions.
    # This is because if the attacker Eve somehow gets the privateKey, the user Bob is already compromised.
    # Hence, if Eve somehow gets the privateKey and resets the security questions, the user is already compromised.
    # The user would therefore need to use case 3 to make the private key secure again.
    # However, what happens if Eve somehow applies case 3? Well, since we have the recovery code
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
        return keyRecord, recoveryCode

    # Case 1.C+: see HelpDesk.setupPhoneVerification for the corresponding usage scenario.
    def setupPhoneVerification(self, user, phoneNumber: str):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.setupPhoneVerification ======")

        self.hD.setupPhoneVerification(user, phoneNumber)

        if (config.TEST_MODE): print(f"====== End EncryptionManager.setupPhoneVerification ======\n")

    # Case 2: Helpdesk recovery path using the recovery code
    def recoverResetPrivateKey(self, user, recoveryCode, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.recoverResetPrivateKey ======")

        if not self.verifyIdentity(user, emailCode, questionAnswers, phoneNumber):
            raise SecurityVerificationError()

        self._ensureKeyLoaded(user)
        
        keyRecord, newSymmetricKey = self.hD.recoverResetPrivateKey(user, recoveryCode)

        self.keyRecordDBAdapter.update(keyRecord)
        if (config.TEST_MODE): print(f"====== End EncryptionManager.recoverResetPrivateKey ======\n")
        # newSymmetricKey must be shown to the user exactly once here and never logged/stored.
        return keyRecord, newSymmetricKey

    # Case 3: Helpdesk recovery (last resort) when both the passphrase and master key are lost.
    # Old (now-undecryptable) journal entries/key records are intentionally left
    # in place -- no wipe is performed here or by HelpDesk.
    def Reprovision(self, user, emailCode: str = None, questionAnswers: dict = None, phoneNumber: str = None):
        if (config.TEST_MODE): print(f"\n====== EncryptionManager.Reprovision ======")
        if (config.TEST_MODE): print(f"Reprovisioning for user: {user.getUsername()}")

        if not self.verifyIdentity(user, emailCode, questionAnswers, phoneNumber):
            raise SecurityVerificationError()

        keyRecord, recoveryCode, newPassphrase = self.hD.reprovision(user)
        keyRecord.setUsername(user.getUsername())
        self.keyRecordDBAdapter.add(keyRecord)

        if (config.TEST_MODE): print(f"====== End EncryptionManager.Reprovision ======\n")
        # recoveryCode and newPassphrase must be shown to the user exactly once here and never logged/stored.
        return keyRecord, recoveryCode, newPassphrase

not working