import os
import shutil
import yaml

from photobooth.settings_manager import Settings

# FOLDERS EXPLANATION
#
#    user_data
#       |___________> current       [ here the current shots: in future the user would choose from different shots]
#       |___________> originals     [ all the originals chosen shots                                              ]
#       |___________> output        [ all the outputs: cropped and cornered                                       ]
#

"""
FolderManager class manages the folders where photos are stored.
It ensures the consistency of the folders and provides methods to get the paths of the sub-folders.
"""


class FolderManager:

    def __init__(self, main_folder_path: str):
        self._main_folder_path = main_folder_path
        # now the paths of all the sub-folders
        self._user_data_path = os.path.join(main_folder_path, 'user_data')
        self._current_folder_path = os.path.join(self._user_data_path, 'current')
        self._originals_folder_path = os.path.join(self._user_data_path, 'originals')
        self._output_folder_path = os.path.join(self._user_data_path, 'output')

        self._folder_list = [self._user_data_path, self._current_folder_path, self._originals_folder_path,
                             self._output_folder_path]

        # then we check the folders consistency
        self._folder_consistency_assurance(self._folder_list)

    def _folder_consistency_assurance(self, folder_list):
        """
        Method which checks if the main folder and the sub-folders exist.
        If not, they will be created.
        """

        # if the sub-folders are missing, they will be created
        for folder in folder_list:
            if not os.path.exists(folder):
                os.makedirs(folder)
                os.chmod(folder, 0o777)

    def get_current_path(self) -> str:
        """
        Method which returns the current folder path.
        :return: current folder path"""

        return self._current_folder_path

    def get_originals_path(self) -> str:
        """
        Method which returns the originals folder path.
        :return: originals folder path"""

        return self._originals_folder_path

    def get_output_folder_path(self) -> str:
        """
        Method which returns the output folder path.
        :return: output folder path"""

        return self._output_folder_path

    def clean_current_path(self, chosen_photo_path: str) -> str:
        """
        Move all files from the current folder to the originals folder but save the new path of the chosen shot
        :param chosen_photo_path: old path of the photo which we will hold
        :return: pointed photo new path
        """

        new_photo_path = ''

        for filename in os.listdir(self._current_folder_path):

            original_file_complete_path = os.path.join(self._current_folder_path, filename)
            destination_path = os.path.join(self._originals_folder_path, filename)
            shutil.move(original_file_complete_path, destination_path)

            if original_file_complete_path == chosen_photo_path:
                new_photo_path = destination_path

        return new_photo_path


"""
FileNaming class manages the photo naming convention.
It provides methods to get the photo name according to the convention and to increment the session number.
"""


class FileNaming:

    def __init__(self, folders: FolderManager, settings: Settings):
        from photobooth.consts import TEMP_DATA_PATH
        self._folders = folders
        self._settings = settings

        self._current_folder_path = self._folders.get_current_path()
        self._temp_data_path = TEMP_DATA_PATH
        self._ensure_file_exists()

    def _ensure_file_exists(self):
        if not os.path.exists(self._temp_data_path):
            with open(self._temp_data_path, 'w') as f:
                yaml.dump({'photos': [], 'edits': [], 'session': '0000'}, f, default_flow_style=False,
                          allow_unicode=True)

    def get_photo_name(self) -> str:
        """
        Method which returns the photo name according to the naming convention.
        Photo number in the current folder is considered.
        :return: photo name
        """

        with open(self._temp_data_path, 'r') as yaml_file:
            yaml_dict = yaml.safe_load(yaml_file)

        session_number = yaml_dict["session"]

        photo_number = self.get_string_from_photo_number(len(os.listdir(self._current_folder_path)) + 1)

        return f"{self._settings.get_event_name()}_{self.get_string_from_session_number(int(session_number) + 1)}_{photo_number}.jpg"

    def get_string_from_photo_number(self, photo_number):
        """
        Method which returns the photo number as string.
        :return: photo number as string
        """

        if len(str(photo_number)) == 1:
            return f"0{photo_number}"

        return photo_number

    def get_string_from_session_number(self, session_number):
        """
        Method which returns the session number as string.
        :return: session number as string
        """

        if len(str(session_number)) == 1:
            return f"000{session_number}"
        elif len(str(session_number)) == 2:
            return f"00{session_number}"
        elif len(str(session_number)) == 3:
            return f"0{session_number}"

        return session_number

    def increment_session_number(self):
        """
        Method which increments the session number in the temp_data.yaml file.
        Then it updates the yaml file.
        :return: new session number
        """

        with open(self._temp_data_path, 'r') as yaml_file:
            yaml_dict = yaml.safe_load(yaml_file)

        yaml_dict["session"] = self.get_string_from_session_number(int(yaml_dict["session"]) + 1)

        with open(self._temp_data_path, 'w') as f:
            yaml.dump(yaml_dict, f, default_flow_style=False, allow_unicode=True)

        return yaml_dict["session"]

    def sync_session_with_photo(self, photo_path: str):
        """
        After a disaster recovery, makes sure the session number is at least
        the one written in the recovered photo name (EVENT_SSSS_NN.jpg).
        """

        name = os.path.splitext(os.path.basename(photo_path))[0]
        try:
            photo_session = int(name.rsplit('_', 2)[1])
        except (IndexError, ValueError):
            return  # unexpected name format: leave the session as it is

        with open(self._temp_data_path, 'r') as yaml_file:
            yaml_dict = yaml.safe_load(yaml_file)

        if photo_session > int(yaml_dict["session"]):
            yaml_dict["session"] = self.get_string_from_session_number(photo_session)
            with open(self._temp_data_path, 'w') as f:
                yaml.dump(yaml_dict, f, default_flow_style=False, allow_unicode=True)


"""
AssetManager class manages the assets used in the photobooth, such as corners.
It provides methods to get the names of the available corners and to check if there is only one available.
"""


class AssetManager:

    def __init__(self, settings: Settings):
        self._settings = settings
        self._default_frame_path = self._settings.get_default_frame_path()
        self._main_folder_path = self._settings.get_main_folder_path()

        self._asset_folder_path = str(os.path.join(self._main_folder_path, "assets"))
        self._folder_list = [self._asset_folder_path]

        self._folder_consistency_assurance(self._folder_list)

    def _folder_consistency_assurance(self, folder_list):
        """
        Method which checks if the main folder and the sub-folders exist.
        If not, they will be created.
        """

        # if the sub-folders are missing, they will be created
        for folder in folder_list:
            if not os.path.exists(folder):
                os.makedirs(folder)
                os.chmod(folder, 0o777)

                shutil.copy(self._default_frame_path, self._asset_folder_path)

    def get_asset_folder_path(self):
        return self._asset_folder_path

    def is_frame_single(self) -> bool:
        """
        Method which checks if the assets folder contains only one effect.
        :return: True if only one effect is present, False otherwise
        """

        # check if the assets folder contains only one frame
        # if so, then we can skip the user choice
        if len(self.get_corners_names()) == 1:
            return True
        else:
            return False

    def get_asset_path_from_name(self, asset_name : str) -> str:
        """
        Method which returns the effect path starting from its name.
        :return: effect path
        """

        # WARNING: if this function is not in the main folder of the project,
        # it will not work properly
        return os.path.join(self._asset_folder_path, asset_name)

    def get_corners_names(self) -> list:
        """
        Method which returns the names of the available corners in the assets folder.
        :return: corner names list
        """

        allowed_extensions = ('.jpeg', '.jpg', '.png')

        # get the names of the corners
        corner_list = []
        for asset in os.listdir(self._asset_folder_path):
            name, ext = os.path.splitext(asset)
            if ext.lower() in allowed_extensions:
                corner_list.append(name)

        return corner_list

    def get_extension_from_frame_name(self, frame_name: str) -> str | None:
        """
        Method which looks for a frame in the assets folder and returns its extension.
        The frame name can be given with or without extension (e.g. 'frame' or 'frame.png').
        Only .jpeg, .jpg and .png are accepted, case-insensitively (e.g. '.PNG' is fine).
        :param frame_name: name of the frame file
        :return: the extension as it is on disk (e.g. '.png', '.JPG'), None if the file
                 does not exist or has an unsupported extension
        """

        allowed_extensions = ('.jpeg', '.jpg', '.png')

        for asset in os.listdir(self._asset_folder_path):
            if not os.path.isfile(os.path.join(self._asset_folder_path, asset)):
                continue

            asset_name, asset_ext = os.path.splitext(asset)
            if asset_ext.lower() not in allowed_extensions:
                continue

            if frame_name in (asset, asset_name):
                return asset_ext

        return None
