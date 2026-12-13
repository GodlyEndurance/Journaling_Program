'''
User.py

Manages user information within the journaling program.

'''
import os
import sys

# config lives in the Journaling package, which has no package/path link to
# Security. Add it to sys.path so TEST_MODE can be checked here too.
_JOURNALING_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Journaling")
if _JOURNALING_DIR not in sys.path:
    sys.path.insert(0, _JOURNALING_DIR)

import config

# RQ: User needs an email address, as it is required for account recovery and communication purposes.
# The attacker Eve can hijack the user's rawSymmetricKey, if there is no email.
# Case 3 of Helpdesk needs no authentication
# Case 1 of Helpdesk requires user authentication, only needing the rawSymmetricKey. However, if Eve also has Bob's 
# rawSymmetricKey, Eve can impersonate Bob and reset his security questions, compromising the account.
# Then, Bob and Eve would fight over control of the rawSymmetricKey via case 3.
'''
To prevent this, 
1. The email must be unique and verified by the authentication external service
2. Ensure the account password is hashed (so that Eve cannot feasibly attain the password)
3. Make it so that if you reset the password, every person logged into the account is forced to re-authenticate with the new password.
4. Have Email-based verification and confirmation
5. Delay and cancel window on Case 3
    - Starting Case 3 only schedules it. It runs after a wait of 48–72 hours.
    - Bob gets an email right away with a "Cancel" link. Case 3 stays pending until the window ends, and Bob can cancel it at any time before then.
    - Until it runs, nothing is deleted, so a mistaken or malicious request is reversible.
    - Eve can no longer wipe the account instantly. Bob has time to notice and cancel.
6. Email on every case 
    - Send a notice for each of Case 1, Case 2, Case 3, sQ reset and recovery-code regeneration. Include the time and a "This wasn't me" link.
    - This is how Bob finds out Eve is acting.
7. Guarding email changes
    - Changing the email needs the login password plus a confirmation link sent to the old email. Then wait a few days before it takes effect, and notify the old address.
    - Without this, Eve with the rawSymmetricKey could swap in her own email and take over every future recovery step.

Why? 
- If Eve somehow attains Bob's email address and password, she would need the password of this site's account as well.
- If Eve somehow attains Bob's rawSymmetricKey, she would still need access to Bob's email and the account password 
    to perform sensitive actions like changing the email or resetting security questions.
- If Eve somehow attains (this site's) Bob's username(email) and password, she would still need the rawSymmetricKey 
- If Eve somehow attains all of Bob's email, password, and rawSymmetricKey, she could potentially perform sensitive actions, 
    but the multi-step verification and waiting periods still provide opportunities for Bob to notice and cancel unauthorized changes.
    - This is a double-edged sword, since Eve can also block Bob's changes.
- Furthermore, it doesn't need to be solely "Eve". 
    - If hacker A gets access to Bob's email, hacker B gets access to Bob's (this site's) password 
    (email address is the username), and hacker C gets access to Bob's rawSymmetricKey, 
    and they coordinate, then it becomes a full compromise, where Bob's files will always be decrypted by the attackers.
    - We depend on the email service to provide security to the user such that Bob can change his email password to 
        recover control of his email account if it is compromised.
        - This could potentially close hacker A's part.
        - This could also potentially close hacker B's part, since it would require the confirmation from the email service to change the email password.
        - This cannot close hacker C's part, as the rawSymmetricKey is independent of the email and password.
    - The security of Bob's account is therefore a shared responsibility between the user, the site, and the email service.


- Let's say Eve somehow tries to change Bob's password. The email service should report this action to Bob immediately, giving him the opportunity to cancel it if it wasn't initiated by him.
- Similarly, any attempt to change the email address or security questions should trigger an immediate notification to Bob, allowing him to take corrective action if necessary.
- In essence, the combination of multi-step verification, waiting periods, and immediate notifications creates multiple layers of defense against unauthorized access, even if Eve manages to obtain some of Bob's credentials.


'''
class User():
    def __init__(self, username: str, email: str):
        self.username = username
        self.email = email

        # Should not be stored inside the DB
        self.rawSymmetricKey = ""      # Symmetric key (to be transformed with a salt to encrypt dataKey, an AES key for encryption/decryption)
                                        # View this as the component to unlock the encrypted key and get the plaintext key to unlock the file.

        self.password = ""
        # question -> {"salt": bytes, "answerHash": bytes}. Empty until the
        # user opts in via EncryptionManager.setupSecurityQuestions.
        self.securityQuestions: dict = {}
        # Empty until the user opts in via EncryptionManager.setupPhoneVerification.
        self.phoneNumber: str = ""
        # {"salt": bytes, "codeHash": bytes, "expiresAt": datetime} or None.
        # Set by EncryptionManager.sendEmailVerificationCode, consumed (and
        # cleared) by EncryptionManager.emailVerification -- one-time use.
        self.emailVerificationCode: dict = None
        self.encryptChoice = True

    # Secrets (passphrase/password) are never printed, even in TEST_MODE.
    def setPrivateKey(self, phrase: str):    # TODO: setSymmetricKey
        if (config.TEST_MODE): print(f"\nSetting private key: [redacted, {len(phrase)} chars]")
        self.rawSymmetricKey = phrase
        if (config.TEST_MODE): print(f"Private key set: [redacted, {len(self.rawSymmetricKey)} chars]")

    def getPrivateKey(self):                 # TODO: getSymmetricKey
        print(f"\nGetting private key: [redacted, {len(self.rawSymmetricKey)} chars]")
        return self.rawSymmetricKey

    def getUsername(self) -> str:
        print(f"\nGetting username: {self.username}")
        return self.username

    def getEmail(self) -> str:
        print(f"\nGetting email: {self.email}")
        return self.email

    def getEncryptChoice(self) -> bool:
        print(f"\nGetting encrypt choice: {self.encryptChoice}")
        return self.encryptChoice

    def setEncryptChoice(self, encryptChoice: bool):
        if (config.TEST_MODE): print(f"\nSetting encrypt choice: {encryptChoice}")
        self.encryptChoice = encryptChoice
        if (config.TEST_MODE): print(f"Encrypt choice set to: {self.encryptChoice}")

    def setUsername(self, username: str):
        if (config.TEST_MODE): print(f"\nSetting username: {username}")
        self.username = username
        if (config.TEST_MODE): print(f"Username set to: {self.username}")

    def setEmail(self, email: str):
        if (config.TEST_MODE): print(f"\nSetting email: {email}")
        self.email = email
        if (config.TEST_MODE): print(f"Email set to: {self.email}")

    def setPassword(self, password: str):
        if (config.TEST_MODE): print(f"\nSetting password: [redacted, {len(password)} chars]")
        self.password = password
        if (config.TEST_MODE): print(f"Password set: [redacted, {len(self.password)} chars]")

    def getPassword(self) -> str:
        print(f"\nGetting password: [redacted, {len(self.password)} chars]")
        return self.password

    # Answer hashes are not printed, only question text and hash/salt length.
    def setSecurityAnswerHash(self, question: str, salt: bytes, answerHash: bytes):
        if (config.TEST_MODE): print(f"\nSetting security answer hash for question: {question!r} [hash redacted, {len(answerHash)} bytes]")
        self.securityQuestions[question] = {"salt": salt, "answerHash": answerHash}
        if (config.TEST_MODE): print(f"Security answer hash set for question: {question!r}")

    def getSecurityQuestions(self) -> dict:
        print(f"\nGetting security questions: {list(self.securityQuestions.keys())}")
        return self.securityQuestions

    def setPhoneNumber(self, phoneNumber: str):
        if (config.TEST_MODE): print(f"\nSetting phone number: [redacted, {len(phoneNumber)} chars]")
        self.phoneNumber = phoneNumber
        if (config.TEST_MODE): print(f"Phone number set: [redacted, {len(self.phoneNumber)} chars]")

    def getPhoneNumber(self) -> str:
        print(f"\nGetting phone number: [redacted, {len(self.phoneNumber)} chars]")
        return self.phoneNumber

    # Code value/hash is never printed, only salt/hash lengths.
    def setEmailVerificationCode(self, salt: bytes, codeHash: bytes, expiresAt):
        if (config.TEST_MODE): print(f"\nSetting email verification code: [hash redacted, {len(codeHash)} bytes], expires {expiresAt}")
        self.emailVerificationCode = {"salt": salt, "codeHash": codeHash, "expiresAt": expiresAt}

    def getEmailVerificationCode(self) -> dict:
        return self.emailVerificationCode

    def clearEmailVerificationCode(self):
        if (config.TEST_MODE): print(f"\nClearing email verification code")
        self.emailVerificationCode = None
