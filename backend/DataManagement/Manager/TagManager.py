'''
TagManager.py

To manage the creation, editing, and retrieval of tags in the journaling program.

'''
from Resource.Tag import Tag
from Resource.File import File
from Resource.TemplateType import TemplateType

''' Requires: Tag class from Resource/Tag.py '''

class TagManager:
    def __init__(self, tagDatabaseAdapter):
        self.dA = tagDatabaseAdapter

    ''' 
    Contracted operations for managing tags:
    1. Add a new tag
    2. Edit an existing tag's name
    3. Bind a file with a tag
    4. Retrieve associated files for a tag
    5. Delete a tag
    6. Search for tags by name

    '''

    ''' 1. Add a new tag '''
    def setTagName(self, tag: Tag):
        '''search within tag DB for any existing tag with the same name before setting it '''
        name = tag.getName()

        if self.dA: 
            existing_tag = self.dA.getTagByName(name)
            if existing_tag:
                raise ValueError(f"Tag with name '{name}' already exists.")

        tag.setTagName(name)

        if self.dA:
            self.dA.addTag(name, tag.getAssociatedFile())

     ''' 2. Edit an existing tag '''
    def editTagName(self, tag: Tag, new_name: str):
        ''' Contracted operations:
        1. Check if the tag's current name is valid and exists
        2. Check if the tag's new name already exists
        3. Update the tag's name in the tag DB and respective template DBs for said file
        '''

        '''
        TODO: Yes, the child tag's name = the parent tags and the child tag's name. 
            When the user tries to rename it, 
            the system MUST display the whole parent tags and child tag's name for said child tag name, 
            to ensure whether the user wants the tag to be in said parent or another parent. '''

        ''' 1. Check if the tag's current name is valid and exists '''
        if tag.getName() is None:
            raise ValueError("Tag must have a valid name before editing.")

        ''' 2. Check if the tag's new name already exists '''
        if self.dA:
            existing_tag = self.dA.getTagByName(new_name)
            if existing_tag:
                raise ValueError(f"Tag with name '{new_name}' already exists.")

        ''' 3. Update the tag's name in the tag DB and respective template DBs for said file '''
        self.dA.renameTag(tag, new_name)
  


    ''' 3. Bind file with a tag '''
    def bindTag_withFile(self, tag: Tag, file: File):

        '''
        Contracted operations for binding a file with a tag:
        1. Ensure the file has a template set
        2. Use the database adapter to bind the file with the tag.
                That is, the file did not have said tag previously bound to it before.
        '''

        if self.dA:
            self.dA.bindTag_withFile(file, tag)

    ''' 4. Unbind a file from a tag '''
    def unbindTag_fromFile(self, tag: Tag, file: File):
        if self.dA:
            self.dA.unbindTag_fromFile(file, tag)

    ''' 5. Retrieve associated files for a tag '''
    def populateAssociatedFiles(self, tag: Tag):
        if self.dA: 
            '''Requires array'''
            files = self.dA.getAssociatedFilesByTagName(tag.getName())
            tag.setAssociatedFiles(files if files else [])

    def specifyTemplate_populateAssociatedFiles(self, tag: Tag, template: TemplateType):
        if self.dA:
            files = self.dA.getAssociatedFilesByTagNameAndTemplate(tag.getName(), template)
            tag.setAssociatedFiles(files if files else [])

    
    ''' 6. Delete a tag '''
    def deleteTag(self, tag: Tag):
        if self.dA:
            name = tag.getName()
            self.dA.deleteTagByName(name)

    ''' 7. Search for tags by name '''
    def searchTags(self, tagName: str):
        ''' given tag1, search for all child tags of tag1, such that tag1::tag2, tag1::tag3, tag1::tag2::tag3, etc. '''
        ''' Extra: if tag1::tag2 is searched, also display child tags of tag2, such as (tag1::tag2)::tag3, etc. '''

        ''' That is, 
        1. search for the tag
        2. if the user hasn't pressed "enter" yet, also show potential child tags as suggestions. '''

        '''
        Ensure that the displayed search results are in a list. 
            Since each tag's name is unique, then there will not be a dropdown for multiple tags.
            Instead, it will list the tags and its child tags for the SUGGESTION

            If the user already presses "enter" to select a tag, then the suggestions will no longer be displayed.

        '''

        pass

   
 

   