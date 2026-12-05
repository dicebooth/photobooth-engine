# NOTE
# sometimes the format can cause some errors, bitmap are preferred in such cases
# lp uses cups underneath
# alternative to lp is pycups which has some nice features to control the print flow (we don't need these features)
# both have a way to determine the additional settings of the printer
# for lp is : lpoptions -p name_printer -l
# to know the printer name: lpstat -p
# then we use the flag StpiShrinkOutput=Shrink to make the image use all the paper
# *Shrink Crop Expand
# the preceding flag is present in the gutenprint set (gutenprint is not installed in minimal distro), otherwise similar ones are:
# fit-to-page / scaling=X / fitplot
# it is possible to check if the printer is supported by gutenprint here: https://gimp-print.sourceforge.io/p_Supported_Printers.php
# warning: if the printer is supported by gutenprint it does not mean that has the flag StpiShrinkOutput=Shrink
import subprocess
import shutil
import os


class Printer:

    def __init__(self, printer_name, user_options=None, print_size=None, mock=False, enable_hotfolder=False,
                 hotfolder_path=''):
        from photobooth.consts import DEFAULT_PRINT_SIZE
        self.printer_name = printer_name
        self.print_size = print_size or DEFAULT_PRINT_SIZE
        self.mock = mock
        self.enable_hotfolder = enable_hotfolder
        self.hotfolder_path = hotfolder_path
        self._filling_command = ""
        self._has_error = False
        if user_options:
            self._filling_command = " ".join(f"-o {key}={value}" for key, value in user_options.items()) + " "

    @property
    def has_error(self) -> bool:
        """True if the most recent print or preparation failed."""
        return self._has_error

    def prepare(self) -> None:
        self._has_error = False

        if self.mock:
            print("Mock printer enabled. Skipping printer preparation.")
            return

        # If print size is 4x6 and we are on a QW410, enable multicut (Cutter=2Inch)
        if self.print_size == '4x3' and 'qw410' in self.printer_name.lower():
            self._filling_command = "-o media=dnp4x6 -o Cutter=2Inch "
            return

        if self._filling_command == "":
            # here we check which command to execute to fill the corner
            # check for
            from photobooth.consts import POSSIBLE_PRINTER_OPTIONS, BEST_OPTION_VALUE
            possible_printer_options = POSSIBLE_PRINTER_OPTIONS
            best_option_value = BEST_OPTION_VALUE

            supported_options = self.get_printer_options(self.printer_name)

            for possible_option in possible_printer_options.keys():
                if possible_option in supported_options:
                    self._filling_command += f"-o {possible_option}={best_option_value[possible_option]} "
                    break

    def get_printer_options(self, printer_name):
        try:
            # Esegue il comando lpoptions -p <stampante> -l e ottiene l'output
            result = subprocess.run(
                ["lpoptions", "-p", printer_name, "-l"],
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout
        except subprocess.CalledProcessError as e:
            return f"Errore: {e}"

    def print_image(self, file_path, printed_photos_number=0):
        if self.mock:
            print(f"Mock printer: keeping final file at {file_path} and not printing.")
            return

        if self.enable_hotfolder:
            if not self.hotfolder_path or not os.path.isdir(self.hotfolder_path):
                self._has_error = True
                raise FileNotFoundError(f"Hotfolder directory does not exist: {self.hotfolder_path}")
            target_path = os.path.join(self.hotfolder_path, os.path.basename(file_path))
            print(f"Hotfolder enabled: copying {file_path} to {target_path}")
            try:
                shutil.copy(file_path, target_path)
            except OSError:
                self._has_error = True
                raise
            self._has_error = False
            try:
                os.chmod(target_path, 0o777)
            except OSError:
                pass
            return

        """
        command = [
            'lp', '-d', self.printer_name,
            # '-o', 'media=4x6',
            # '-o', 'PageSize=4x6',
            # '-o', 'fit-to-page',  # Adatta l'immagine alla pagina
            '-o', 'StpiShrinkOutput=Shrink',
            file_path]
        """
        """
        command = [
                'lp', '-d', self.printer_name,
                self._filling_command.split(),
                file_path]
        """

        command = [
                      'lp', '-d', self.printer_name
                  ] + self._filling_command.split() + [file_path]

        try:
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._has_error = False
            print(f'printed photos n.{printed_photos_number} and {printed_photos_number + 1}')
        except subprocess.CalledProcessError as e:
            self._has_error = True
            print(f"An error occurred while printing: {e}")
        except FileNotFoundError:
            self._has_error = True
            print("The 'lp' command was not found. Ensure CUPS is installed.")
