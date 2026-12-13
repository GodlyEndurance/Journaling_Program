
'''
Login.py

'''

# RQ: User cannot change their username after registration. (It could be possible, but there's too much overhead with the tables)
from UserDatabaseAdapter import UserDatabaseAdapter

class Login:
    def __init__(self, username, password, dA: UserDatabaseAdapter):
        self.username = username
        self.password = password
        self.dA = dA

    def reset_password(self, new_password):
        if not checkPasswordStrength(new_password):
            raise ValueError("Password does not meet strength requirements.")
        self.password = new_password

    def authenticate(self, username, password):
        return self.username == username and self.password == password

    def forgot_password(self):
        self.password = None


class Register:
    def __init__(self, username, password, dA: UserDatabaseAdapter):
        self.username = username
        self.password = password
        # self.email if Google Authentication is used (?)
        self.dA = dA

    def setUpUser(self, username, password):
        if not checkPasswordStrength(password):
            raise ValueError("Password does not meet strength requirements.")
        if self.checkDuplicateUsername(username):
            raise ValueError("Username already exists.")
        self.username = username
        self.password = password

    # Private
    # To update: There should be no userid persay, but the username
    def checkDuplicateUsername(self, username):
        user = self.dA.getUserByUsername(username)

        # No duplicate found
        if user is None: return False

        # Duplicate found
        return True


# Global function to check password strength
def checkPasswordStrength(password):
    # Example check: password must be at least 8 characters long
    # Must also contain at least one uppercase letter, one lowercase letter, a digit, and a special character
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_special = any(not c.isalnum() for c in password)
    return len(password) >= 8 and has_upper and has_lower and has_digit and has_special