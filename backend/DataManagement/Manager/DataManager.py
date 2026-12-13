'''
DataManager.py

'''

from PageManager import PageManager
from StorageManager import StorageManager

# Bridge between facade (e2e) pattern and the lower-level implementations.
class DataManager():
    def __init__(self):
        self.pM = PageManager(self)
        self.sM = StorageManager(self)

    # ALL operations of the E2E.py for the PM AND SM SHOULD BE HANDLED THROUGH THIS CLASS


 # ===================== Storage tree access (read-only views of sM's named folders) =====================

    @property
    def root(self) -> Folder:
        return self.sM.root

    @property
    def subroot(self) -> Folder:
        return self.sM.subroot

    @property
    def favorites(self) -> Folder:
        return self.sM.subroot1

    @property
    def entryRootY(self) -> Folder:
        return self.sM.entryRootY

    @property
    def entryRootM(self) -> Folder:
        return self.sM.entryRootM

    @property
    def entryRootW(self) -> Folder:
        return self.sM.entryRootW

    @property
    def entryRootD(self) -> Folder:
        return self.sM.entryRootD

    # Replaces StorageManager's fresh skeleton with a tree loaded from
    # persistence. StorageManager's business-rule checks compare against these
    # specific instances (e.g. `folder == self.subroot`), so the loaded folders
    # must replace the skeleton's rather than sit beside them. Any argument
    # left as None keeps its current folder.
    def LoadTree(self, root: Folder, subroot: Folder = None, favorites: Folder = None,
                 entryRootY: Folder = None, entryRootM: Folder = None,
                 entryRootW: Folder = None, entryRootD: Folder = None):
        self.sM.root = root
        if subroot is not None:
            self.sM.subroot = subroot
        if favorites is not None:
            self.sM.subroot1 = favorites
        if entryRootY is not None:
            self.sM.entryRootY = entryRootY
        if entryRootM is not None:
            self.sM.entryRootM = entryRootM
        if entryRootW is not None:
            self.sM.entryRootW = entryRootW
        if entryRootD is not None:
            self.sM.entryRootD = entryRootD

    # Appends directly (not via Add(), which would reparent) -- mirrors what
    # StorageManager.ToggleFavorite does: Favorites shares the same file
    # object reference as its real folder.
    def AddToFavoritesView(self, file: File):
        self.sM.subroot1.children.append(file)

    ''' Education, Journaling, and Work DB'''
    # ===================== Storage operations: sM =====================

    def DisplayAll(self, metric: SortMetric):
        self.sM.DisplayAll(metric)

    def DisplayFolder(self, folder: Folder, metric: SortMetric):
        self.sM.DisplayFolder(folder, metric)

    def DisplayFile(self, file: File):
        self.sM.DisplayFile(file)

    def Add(self, node: StorageNode, folder: Folder):
        self.sM.Add(node, folder)

    def Rename(self, node: StorageNode, newName: str):
        self.sM.Rename(node, newName)

    def Move(self, node: StorageNode, folder: Folder):
        return self.sM.Move(node, folder)

    def Delete(self, node: StorageNode):
        self.sM.Delete(node)

    def ToggleFavorite(self, file: File):
        self.sM.ToggleFavorite(file)

    def DuplicateFile(self, file: File, folder: Folder):
        self.sM.DuplicateFile(file, folder)

    '''Journaling DB and Work DB'''
    # ===================== Page operations: pM =====================

    def Undo(self):
        self.pM.Undo()

    def CreatePage(self, node: StorageNode, folder: Folder):
        self.pM.CreatePage(node, folder)

    def AddItem(self, file: File, item: Item):
        self.pM.AddItem(file, item)

    def EditItem(self, file: File, item: Item, newText: str):
        self.pM.EditItem(file, item, newText)

    def DeleteItem(self, file: File, item: Item, position: int):
        self.pM.DeleteItem(file, item, position)
