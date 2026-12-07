import os

from photobooth.core.folder_manager import FolderManager
from photobooth.user_interaction import UserInterface


def resume_old_session(folders: FolderManager, ui: UserInterface):
    """
    This method implements disaster recovery procedure.
    If in the current folder there are some photos, the user is asked if they want to resume the old session.
    If yes, the photos in the current folder are returned.
    If no, the current folder is cleaned.
    :param current_path: the path of the current folder
    :return: the list of the photos in the current folder if the user wants to resume the old session, False otherwise
    """

    current_folder_path = folders.get_current_path()

    if len(os.listdir(current_folder_path)) != 0:
        print('maybe some error occurred in the last session')
        choice = input('do you want to resume it? [y]/n: ')
        if choice.strip().lower() in ('y', ''):
            return ui.visualize_current_photos()
        else:
            folders.clean_current_path('')
            return False

    return False