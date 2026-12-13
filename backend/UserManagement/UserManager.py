'''
UserManager.py

Manages user accounts and interactions with the User class.

'''

from Login import Login, Register
from User import User
from UserDatabaseAdapter import UserDatabaseAdapter

class UserManager:
    def __init__(self):
        self.login = Login()
        self.register = Register()
        self.dA = UserDatabaseAdapter()

    def addUser(self, user: User):
        self.users.append(user)
        self.dA.addUser(user)

    def authenticateUser(self, username: str, password: str):
        return self.login.authenticate(username, password)

    def removeUser(self, user: User):
        self.users.remove(user)
        self.dA.removeUser(user)

    def editUserPassword(self, user: User, new_password: str):
        user.setPassword(new_password)
        self.dA.updateUser(user)

    def getUser(self, username: str):
        return self.dA.getUser(username) # For profile information for said user. The password should be hidden with "*"

