
Resource class(es):
1. StorageNode: File and Folder
2. Command
3. Item

Manager/ Bridge class(es):
1. DataManager (bridges both (2) and (3))
2. PageManager –> For managing file creation and file content(s) (as Item(s)), using ItemActionHistory
3. StorageManager –> For managing filesystem structure, using Sorter

Transformer class(es):
1. Sorter –> Uses StorageNode(s): sorts them
2. ItemActionHistory –> Uses Command(s): executes them or undos them

