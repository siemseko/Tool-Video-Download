import sys
import os
import requests
import yt_dlp
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QListWidget, QLabel,
                             QFileDialog, QProgressBar, QMessageBox, QLineEdit,
                             QTextEdit, QTabWidget, QCheckBox, QGroupBox, QFrame,
                             QDialog, QDialogButtonBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon, QFontDatabase
import subprocess
import shutil

class MultipleUrlsDialog(QDialog):
    """Dialog for adding multiple URLs at once with a modern design."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Multiple URLs")
        self.setModal(True)
        self.setMinimumWidth(500)
        self.setMinimumHeight(400)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        instructions = QLabel("Enter one URL per line. You can paste multiple URLs from clipboard.")
        instructions.setWordWrap(True)
        instructions.setStyleSheet("color: #BBBBBB; font-size: 13px; margin-bottom: 10px;")
        layout.addWidget(instructions)
        
        self.urls_text = QTextEdit()
        self.urls_text.setPlaceholderText("Paste URLs here, one per line...\nExample:\nhttps://www.facebook.com/video1\nhttps://www.facebook.com/video2")
        self.urls_text.setStyleSheet("""
            QTextEdit {
                background-color: #2D2D30;
                border: 2px solid #3E3E42;
                border-radius: 8px;
                color: #FFFFFF;
                font-size: 13px;
                padding: 10px;
            }
        """)
        layout.addWidget(self.urls_text)
        
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        
        for button in button_box.buttons():
            if button_box.buttonRole(button) == QDialogButtonBox.AcceptRole:
                button.setStyleSheet("""
                    QPushButton {
                        background-color: #0078D7;
                        color: white;
                        border: none;
                        border-radius: 6px;
                        padding: 8px 16px;
                        font-weight: bold;
                    }
                    QPushButton:hover {
                        background-color: #106EBE;
                    }
                """)
            else:
                button.setStyleSheet("""
                    QPushButton {
                        background-color: #323234;
                        color: white;
                        border: 1px solid #3E3E42;
                        border-radius: 6px;
                        padding: 8px 16px;
                    }
                    QPushButton:hover {
                        background-color: #424245;
                    }
                """)
        
        layout.addWidget(button_box)
        
    def get_urls(self):
        """Return list of URLs from text area"""
        text = self.urls_text.toPlainText().strip()
        if not text:
            return []
        
        urls = [line.strip() for line in text.split('\n') if line.strip()]
        return urls


class DownloadThread(QThread):
    """Thread for handling video downloads to keep the UI responsive."""
    progress_signal = pyqtSignal(int, str, int, int)
    finished_signal = pyqtSignal(str, bool)
    error_signal = pyqtSignal(str)
    
    def __init__(self, urls, download_path, use_cookies=False, cookie_file="", ffmpeg_available=False):
        super().__init__()
        self.urls = urls
        self.download_path = download_path
        self.use_cookies = use_cookies
        self.cookie_file = cookie_file
        self.ffmpeg_available = ffmpeg_available
        self.is_running = True
        self.current_url_index = 0
        
    def run(self):
        total_urls = len(self.urls)
        
        for i, url in enumerate(self.urls):
            if not self.is_running:
                break
            
            self.current_url_index = i
            self.progress_signal.emit(i, f"Processing: {url}", 0, total_urls)
            
            if not os.path.exists(self.download_path):
                os.makedirs(self.download_path)
            
            # Configure yt-dlp options with safe defaults
            ydl_opts = {
                'outtmpl': os.path.join(self.download_path, '%(title)s.%(ext)s'),
                'noplaylist': True,
                'progress_hooks': [self.progress_hook],
                'noprogress': True,
                'referer': 'https://www.facebook.com/',
                'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            
            # Set format based on FFmpeg availability
            if self.ffmpeg_available:
                ydl_opts['format'] = 'bestvideo+bestaudio/best'
            else:
                # Use single file format to avoid merging
                ydl_opts['format'] = 'best'
                # Disable format merging
                ydl_opts['merge_output_format'] = None
            
            # Add cookies if enabled
            if self.use_cookies and self.cookie_file and os.path.exists(self.cookie_file):
                ydl_opts['cookiefile'] = self.cookie_file
            
            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    # First try to extract info without downloading
                    info = ydl.extract_info(url, download=False)
                    video_title = info.get('title', 'Unknown')
                    
                    self.progress_signal.emit(i, f"Downloading: {video_title}", i, total_urls)
                    
                    # Now download
                    ydl.download([url])
                    
                    filename = ydl.prepare_filename(info)
                    self.finished_signal.emit(f"Successfully downloaded: {os.path.basename(filename)}", True)
                    
            except yt_dlp.utils.DownloadError as e:
                error_msg = str(e)
                
                # Handle FFmpeg-related errors
                if "ffmpeg" in error_msg.lower() and "not installed" in error_msg.lower():
                    # Retry with single format
                    try:
                        ydl_opts['format'] = 'best'
                        ydl_opts['merge_output_format'] = None
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])
                            info = ydl.extract_info(url, download=False)
                            filename = ydl.prepare_filename(info)
                            self.finished_signal.emit(f"Downloaded (single format): {os.path.basename(filename)}", True)
                    except Exception as fallback_error:
                        self.error_signal.emit(f"Error downloading {url}: {str(fallback_error)}")
                
                # Handle Facebook-specific errors
                elif "facebook" in url.lower():
                    try:
                        # Try with mobile user agent
                        ydl_opts['user-agent'] = 'Mozilla/5.0 (Linux; Android 10; SM-G981B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/80.0.3987.162 Mobile Safari/537.36'
                        ydl_opts['format'] = 'best'  # Force single format
                        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                            ydl.download([url])
                            info = ydl.extract_info(url, download=False)
                            filename = ydl.prepare_filename(info)
                            self.finished_signal.emit(f"Downloaded with mobile user agent: {os.path.basename(filename)}", True)
                    except Exception as mobile_error:
                        self.error_signal.emit(f"Facebook download error {url}: {str(mobile_error)}")
                else:
                    self.error_signal.emit(f"Error downloading {url}: {error_msg}")
                    
            except Exception as e:
                self.error_signal.emit(f"Unexpected error with {url}: {str(e)}")
        
        if self.is_running:
            self.progress_signal.emit(total_urls, "Download process completed", total_urls, total_urls)
            self.finished_signal.emit("All downloads completed.", True)
        
    def progress_hook(self, d):
        if d['status'] == 'downloading':
            if 'total_bytes' in d and d['total_bytes'] > 0:
                percent = d.get('_percent_str', '').strip()
                self.progress_signal.emit(
                    self.current_url_index, 
                    f"Downloading: {percent}", 
                    self.current_url_index, 
                    len(self.urls)
                )
        
    def stop(self):
        self.is_running = False


class ModernLineEdit(QLineEdit):
    """Modern styled QLineEdit with dark theme and rounded corners."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setStyleSheet("""
            QLineEdit {
                background-color: #2D2D30;
                border: 2px solid #3E3E42;
                border-radius: 8px;
                padding: 10px;
                color: #FFFFFF;
                font-size: 14px;
                selection-background-color: #0078D7;
            }
            QLineEdit:focus {
                border: 2px solid #0078D7;
            }
            QLineEdit:disabled {
                background-color: #1E1E1E;
                color: #656565;
            }
        """)


class ModernButton(QPushButton):
    """Modern styled QPushButton with hover effects and distinct primary/secondary styles."""
    def __init__(self, text, primary=False, *args, **kwargs):
        super().__init__(text, *args, **kwargs)
        self.setCursor(Qt.PointingHandCursor)
        
        if primary:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #0078D7;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    padding: 12px 20px;
                    font-weight: bold;
                    font-size: 14px;
                }
                QPushButton:hover {
                    background-color: #106EBE;
                }
                QPushButton:pressed {
                    background-color: #005A9E;
                }
                QPushButton:disabled {
                    background-color: #323234;
                    color: #656565;
                }
            """)
        else:
            self.setStyleSheet("""
                QPushButton {
                    background-color: #323234;
                    color: white;
                    border: 1px solid #3E3E42;
                    border-radius: 8px;
                    padding: 10px 18px;
                    font-size: 13px;
                }
                QPushButton:hover {
                    background-color: #424245;
                    border: 1px solid #0078D7;
                }
                QPushButton:pressed {
                    background-color: #2D2D30;
                }
                QPushButton:disabled {
                    background-color: #252526;
                    color: #656565;
                    border: 1px solid #2D2D30;
                }
            """)


class ModernListWidget(QListWidget):
    """Modern styled QListWidget with dark theme, rounded corners, and clear item separation."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setStyleSheet("""
            QListWidget {
                background-color: #2D2D30;
                border: 2px solid #3E3E42;
                border-radius: 8px;
                color: #FFFFFF;
                font-size: 13px;
                outline: 0;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #3E3E42;
            }
            QListWidget::item:selected {
                background-color: #0078D7;
                color: white;
            }
            QListWidget::item:hover:!selected {
                background-color: #3E3E42;
            }
            QScrollBar:vertical {
                border: none;
                background: #2D2D30;
                width: 10px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #424245;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover {
                background: #4F4F52;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """)


class ModernProgressBar(QProgressBar):
    """Modern styled QProgressBar with rounded corners and a progress color."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setStyleSheet("""
            QProgressBar {
                border: 2px solid #3E3E42;
                border-radius: 8px;
                text-align: center;
                background-color: #2D2D30;
                color: white;
                font-size: 12px;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #0078D7;
                border-radius: 6px;
            }
        """)


class ModernTextEdit(QTextEdit):
    """Modern styled QTextEdit with a dark theme and custom scrollbar."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setStyleSheet("""
            QTextEdit {
                background-color: #2D2D30;
                border: 2px solid #3E3E42;
                border-radius: 8px;
                color: #FFFFFF;
                font-size: 12px;
                padding: 5px;
            }
            QScrollBar:vertical {
                border: none;
                background: #2D2D30;
                width: 10px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #424245;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover {
                background: #4F4F52;
            }
        """)


class ModernCheckBox(QCheckBox):
    """Modern styled QCheckBox with a custom square indicator."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setStyleSheet("""
            QCheckBox {
                color: #FFFFFF;
                font-size: 13px;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #3E3E42;
                border-radius: 4px;
                background: #2D2D30;
            }
            QCheckBox::indicator:hover {
                border: 2px solid #0078D7;
            }
            QCheckBox::indicator:checked {
                background: #0078D7;
                border: 2px solid #0078D7;
                image: url();
            }
            QCheckBox::indicator:disabled {
                background: #1E1E1E;
                border: 2px solid #2D2D30;
            }
        """)


class VideoDownloaderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.download_thread = None
        self.download_path = ""
        self.cookie_file = ""
        self.ffmpeg_available = False
        
        self.initUI()
        
    def initUI(self):
        self.setWindowTitle('Tool Video Download')
        self.setGeometry(100, 100, 900, 700)
        
        # Central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Apply dark theme
        self.apply_dark_theme()
        
        # Create tabs
        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #3E3E42;
                border-radius: 8px;
                background: #252526;
            }
            QTabBar::tab {
                background: #2D2D30;
                color: #CCCCCC;
                padding: 10px 20px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: #0078D7;
                color: white;
            }
            QTabBar::tab:hover:!selected {
                background: #3E3E42;
            }
        """)
        layout.addWidget(tabs)
        
        # --- Download tab ---
        download_tab = QWidget()
        download_layout = QVBoxLayout(download_tab)
        download_layout.setSpacing(15)
        download_layout.setContentsMargins(15, 15, 15, 15)
        tabs.addTab(download_tab, "Download")
        
        # Title
        title = QLabel('Tool Video Download')
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont("Arial", 18, QFont.Bold))
        title.setStyleSheet("color: #0078D7; margin-bottom: 10px;")
        download_layout.addWidget(title)
        
        # URL input section
        url_group = QGroupBox("Video URLs")
        url_group.setStyleSheet(self.get_groupbox_style())
        url_layout = QVBoxLayout(url_group)
        
        url_input_layout = QHBoxLayout()
        self.url_input = ModernLineEdit()
        self.url_input.setPlaceholderText("Enter Facebook video URL...")
        url_input_layout.addWidget(self.url_input)
        
        self.add_url_btn = ModernButton("Add URL", primary=True)
        self.add_url_btn.clicked.connect(self.add_url)
        url_input_layout.addWidget(self.add_url_btn)
        url_layout.addLayout(url_input_layout)
        
        self.multiple_urls_btn = ModernButton("Paste Multiple URLs")
        self.multiple_urls_btn.clicked.connect(self.add_multiple_urls)
        url_layout.addWidget(self.multiple_urls_btn)
        
        url_layout.addWidget(QLabel("URLs to download:"))
        self.url_list = ModernListWidget()
        url_layout.addWidget(self.url_list)
        
        self.remove_url_btn = ModernButton("Remove Selected URL")
        self.remove_url_btn.clicked.connect(self.remove_url)
        url_layout.addWidget(self.remove_url_btn)
        
        download_layout.addWidget(url_group)
        
        # Download path selection and progress
        path_progress_layout = QHBoxLayout()
        
        # Download path group
        path_group = QGroupBox("Download Path")
        path_group.setStyleSheet(self.get_groupbox_style())
        path_layout = QVBoxLayout(path_group)
        
        path_select_layout = QHBoxLayout()
        self.path_label = QLabel("Download folder: Not selected")
        self.path_label.setStyleSheet("color: #CCCCCC; font-size: 13px;")
        path_select_layout.addWidget(self.path_label)
        self.select_path_btn = ModernButton("Select Folder")
        self.select_path_btn.clicked.connect(self.select_download_path)
        path_select_layout.addWidget(self.select_path_btn)
        path_layout.addLayout(path_select_layout)
        path_progress_layout.addWidget(path_group)
        
        # Progress group
        progress_group = QGroupBox("Progress")
        progress_group.setStyleSheet(self.get_groupbox_style())
        progress_layout = QVBoxLayout(progress_group)
        self.progress_bar = ModernProgressBar()
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)
        self.status_label = QLabel("Ready")
        self.status_label.setStyleSheet("color: #CCCCCC; font-size: 13px;")
        self.status_label.setAlignment(Qt.AlignCenter)
        progress_layout.addWidget(self.status_label)
        path_progress_layout.addWidget(progress_group)
        
        download_layout.addLayout(path_progress_layout)
        
        # Log output
        log_group = QGroupBox("Log")
        log_group.setStyleSheet(self.get_groupbox_style())
        log_layout = QVBoxLayout(log_group)
        self.log_output = ModernTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setLineWrapMode(QTextEdit.NoWrap)
        self.log_output.setMaximumHeight(150)
        log_layout.addWidget(self.log_output)
        download_layout.addWidget(log_group)
        
        # Control buttons
        button_layout = QHBoxLayout()
        self.start_btn = ModernButton("Start Download", primary=True)
        self.start_btn.clicked.connect(self.start_download)
        button_layout.addWidget(self.start_btn)
        self.stop_btn = ModernButton("Stop Download")
        self.stop_btn.clicked.connect(self.stop_download)
        self.stop_btn.setEnabled(False)
        button_layout.addWidget(self.stop_btn)
        self.clear_btn = ModernButton("Clear All")
        self.clear_btn.clicked.connect(self.clear_all)
        button_layout.addWidget(self.clear_btn)
        download_layout.addLayout(button_layout)
        
        # --- Settings tab ---
        settings_tab = QWidget()
        settings_layout = QVBoxLayout(settings_tab)
        settings_layout.setSpacing(15)
        settings_layout.setContentsMargins(15, 15, 15, 15)
        tabs.addTab(settings_tab, "Settings")
        
        settings_title = QLabel('Settings')
        settings_title.setAlignment(Qt.AlignCenter)
        settings_title.setFont(QFont("Arial", 18, QFont.Bold))
        settings_title.setStyleSheet("color: #0078D7; margin-bottom: 10px;")
        settings_layout.addWidget(settings_title)
        
        # Cookies settings
        cookies_group = QGroupBox("Authentication")
        cookies_group.setStyleSheet(self.get_groupbox_style())
        cookies_layout = QVBoxLayout(cookies_group)
        self.use_cookies = ModernCheckBox("Use cookies for authentication")
        cookies_layout.addWidget(self.use_cookies)
        cookie_path_layout = QHBoxLayout()
        self.cookie_label = QLabel("Cookie file: Not selected")
        self.cookie_label.setStyleSheet("color: #CCCCCC; font-size: 13px;")
        cookie_path_layout.addWidget(self.cookie_label)
        self.select_cookie_btn = ModernButton("Select Cookie File")
        self.select_cookie_btn.clicked.connect(self.select_cookie_file)
        cookie_path_layout.addWidget(self.select_cookie_btn)
        cookies_layout.addLayout(cookie_path_layout)
        cookies_help = QLabel("Note: Some Facebook videos require authentication. \nYou can export cookies using browser extensions like 'Get cookies.txt'.")
        cookies_help.setStyleSheet("color: #969696; font-size: 12px; background: #2D2D30; padding: 10px; border-radius: 6px;")
        cookies_help.setWordWrap(True)
        cookies_layout.addWidget(cookies_help)
        settings_layout.addWidget(cookies_group)
        
        # FFmpeg settings
        ffmpeg_group = QGroupBox("FFmpeg")
        ffmpeg_group.setStyleSheet(self.get_groupbox_style())
        ffmpeg_layout = QVBoxLayout(ffmpeg_group)
        self.ffmpeg_status = QLabel("FFmpeg status: Checking...")
        self.ffmpeg_status.setStyleSheet("color: #CCCCCC; font-size: 13px;")
        ffmpeg_layout.addWidget(self.ffmpeg_status)
        
        # FFmpeg download button
        self.download_ffmpeg_btn = ModernButton("Download FFmpeg (Recommended)")
        self.download_ffmpeg_btn.clicked.connect(self.download_ffmpeg)
        ffmpeg_layout.addWidget(self.download_ffmpeg_btn)
        
        ffmpeg_help = QLabel("FFmpeg is required for merging video and audio streams. \nDownload from: https://ffmpeg.org/ \nAdd to PATH or place in the same directory as this application.")
        ffmpeg_help.setStyleSheet("color: #969696; font-size: 12px; background: #2D2D30; padding: 10px; border-radius: 6px;")
        ffmpeg_help.setWordWrap(True)
        ffmpeg_layout.addWidget(ffmpeg_help)
        settings_layout.addWidget(ffmpeg_group)
        settings_layout.addStretch()
        
        self.check_ffmpeg()
        
    def get_groupbox_style(self):
        """Returns the consistent style for all QGroupBoxes."""
        return """
            QGroupBox {
                font-weight: bold;
                color: #CCCCCC;
                border: 2px solid #3E3E42;
                border-radius: 8px;
                margin-top: 10px;
                padding-top: 15px;
                background: #252526;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 8px 0 8px;
                color: #0078D7;
            }
        """

    def apply_dark_theme(self):
        """Applies a dark color palette to the entire application."""
        dark_palette = QPalette()
        dark_palette.setColor(QPalette.Window, QColor(30, 30, 30))
        dark_palette.setColor(QPalette.WindowText, Qt.white)
        dark_palette.setColor(QPalette.Base, QColor(25, 25, 26))
        dark_palette.setColor(QPalette.AlternateBase, QColor(45, 45, 48))
        dark_palette.setColor(QPalette.ToolTipBase, Qt.white)
        dark_palette.setColor(QPalette.ToolTipText, Qt.white)
        dark_palette.setColor(QPalette.Text, Qt.white)
        dark_palette.setColor(QPalette.Button, QColor(45, 45, 48))
        dark_palette.setColor(QPalette.ButtonText, Qt.white)
        dark_palette.setColor(QPalette.BrightText, Qt.red)
        dark_palette.setColor(QPalette.Link, QColor(42, 130, 218))
        dark_palette.setColor(QPalette.Highlight, QColor(0, 120, 215))
        dark_palette.setColor(QPalette.HighlightedText, Qt.black)
        dark_palette.setColor(QPalette.Disabled, QPalette.Text, QColor(101, 101, 101))
        
        self.setPalette(dark_palette)
    
    def check_ffmpeg(self):
        """Check if FFmpeg is available and update the status label."""
        try:
            # Check if ffmpeg is in PATH
            result = subprocess.run(['ffmpeg', '-version'], capture_output=True, text=True, check=True)
            self.ffmpeg_available = True
            self.ffmpeg_status.setText("FFmpeg status: <font color='#4CAF50'>Available</font>")
            self.download_ffmpeg_btn.setEnabled(False)
            self.download_ffmpeg_btn.setText("FFmpeg Available")
        except (subprocess.CalledProcessError, FileNotFoundError):
            # Check if ffmpeg.exe exists in current directory
            if os.path.exists('ffmpeg.exe'):
                self.ffmpeg_available = True
                self.ffmpeg_status.setText("FFmpeg status: <font color='#4CAF50'>Available (local)</font>")
                self.download_ffmpeg_btn.setEnabled(False)
                self.download_ffmpeg_btn.setText("FFmpeg Available")
            else:
                self.ffmpeg_available = False
                self.ffmpeg_status.setText("FFmpeg status: <font color='#F44336'>Not available (will use fallback)</font>")
                self.download_ffmpeg_btn.setEnabled(True)
    
    def download_ffmpeg(self):
        """Open FFmpeg download page in browser."""
        import webbrowser
        webbrowser.open('https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-full.7z')
        QMessageBox.information(self, "FFmpeg Download", 
                               "Please download FFmpeg, extract it, and place ffmpeg.exe in the same directory as this application or add it to your system PATH.")
    
    def add_url(self):
        url = self.url_input.text().strip()
        if url:
            self.url_list.addItem(url)
            self.url_input.clear()
            self.log_output.append(f"<font color='#0078D7'>✓ Added URL:</font> {url}")
        else:
            QMessageBox.warning(self, "Warning", "Please enter a valid URL")
            
    def add_multiple_urls(self):
        """Open dialog to add multiple URLs at once."""
        dialog = MultipleUrlsDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            urls = dialog.get_urls()
            if urls:
                for url in urls:
                    self.url_list.addItem(url)
                self.log_output.append(f"<font color='#0078D7'>📋 Added {len(urls)} URLs in bulk</font>")
            else:
                QMessageBox.warning(self, "Warning", "No valid URLs found. Please enter at least one URL.")
            
    def remove_url(self):
        current_row = self.url_list.currentRow()
        if current_row >= 0:
            item = self.url_list.takeItem(current_row)
            self.log_output.append(f"<font color='#F44336'>✗ Removed URL:</font> {item.text()}")
            
    def select_download_path(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Download Directory")
        if folder:
            self.download_path = folder
            self.path_label.setText(f"Download folder: {folder}")
            self.log_output.append(f"<font color='#4CAF50'>📁 Download directory set to:</font> {folder}")
            
    def select_cookie_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Cookie File", "", "Text Files (*.txt);;All Files (*)")
        if file_path:
            self.cookie_file = file_path
            self.cookie_label.setText(f"Cookie file: {os.path.basename(file_path)}")
            self.log_output.append(f"<font color='#4CAF50'>🍪 Cookie file selected:</font> {file_path}")
            
    def start_download(self):
        if self.url_list.count() == 0:
            QMessageBox.warning(self, "Warning", "Please add at least one URL to download")
            return
            
        if not self.download_path:
            QMessageBox.warning(self, "Warning", "Please select a download folder")
            return
            
        urls = [self.url_list.item(i).text() for i in range(self.url_list.count())]
        
        use_cookies = self.use_cookies.isChecked()
        
        # Show FFmpeg warning if not available
        if not self.ffmpeg_available:
            reply = QMessageBox.question(self, "FFmpeg Not Available", 
                                       "FFmpeg is not available. Downloads will use single-file format (may be lower quality).\n\nDo you want to continue?",
                                       QMessageBox.Yes | QMessageBox.No)
            if reply == QMessageBox.No:
                return
        
        self.download_thread = DownloadThread(urls, self.download_path, use_cookies, self.cookie_file, self.ffmpeg_available)
        self.download_thread.progress_signal.connect(self.update_progress)
        self.download_thread.finished_signal.connect(self.download_finished)
        self.download_thread.error_signal.connect(self.download_error)
        self.download_thread.start()
        
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.progress_bar.setMaximum(len(urls))
        self.progress_bar.setValue(0)
        self.log_output.append("<font color='#FFA500'>🚀 Starting download process...</font>")
        
    def stop_download(self):
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.stop()
            self.download_thread.wait()
            self.status_label.setText("Download stopped")
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.log_output.append("<font color='#F44336'>⏹️ Download process stopped by user</font>")
            
    def update_progress(self, current, message, current_index, total):
        self.progress_bar.setValue(current_index)
        self.progress_bar.setFormat(f"Video {current_index + 1}/{total}")
        self.status_label.setText(message)
        
    def download_finished(self, message, success):
        color = '#4CAF50' if success else '#F44336'
        self.log_output.append(f"<font color='{color}'>✅ {message}</font>")
        
        # Check if all items are downloaded
        if self.progress_bar.value() == self.progress_bar.maximum():
            self.status_label.setText("All downloads completed!")
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.progress_bar.setFormat("Complete!")
            
    def download_error(self, message):
        self.log_output.append(f"<font color='#F44336'>❌ {message}</font>")
        # Don't show message box for every error to avoid spam
        if "ffmpeg" in message.lower():
            QMessageBox.warning(self, "Download Error", f"{message}\n\nPlease install FFmpeg for better quality downloads.")
        else:
            QMessageBox.warning(self, "Download Error", message)
        self.stop_download()
            
    def clear_all(self):
        self.url_list.clear()
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("")
        self.status_label.setText("Ready")
        self.log_output.clear()
        self.download_path = ""
        self.path_label.setText("Download folder: Not selected")
        self.log_output.append("<font color='#0078D7'>🧹 Cleared all URLs and logs</font>")
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    # Set default font
    app.setFont(QFont("Arial", 10))
    
    window = VideoDownloaderApp()
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()