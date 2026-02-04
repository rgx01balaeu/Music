#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
import json
import uuid
import time
import threading
import subprocess
import logging
import textwrap
from datetime import datetime
from pathlib import Path
import re
import random

import telebot
from telebot import types
import requests
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance, ImageOps
from io import BytesIO

# ==================== CONFIGURATION ====================
BOT_TOKEN = "8226211594:AAFuVbGNGlmLIWsqElQeZ9noOVWnfXwDkek"
ADMIN_ID = '8306405497' # Change to your Telegram ID
WATERMARK_TEXT = "VOID SOUL MUSIC"
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB Telegram limit

# ==================== SETUP LOGGING ====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('music_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==================== INITIALIZE BOT ====================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# ==================== DATA STORAGE ====================
class DataStorage:
    def __init__(self):
        self.users_file = "users.json"
        self.playlists_file = "playlists.json"
        self.stats_file = "stats.json"
        self.download_queue = {}
        self.ensure_files()
    
    def ensure_files(self):
        for file in [self.users_file, self.playlists_file, self.stats_file]:
            if not os.path.exists(file):
                with open(file, 'w') as f:
                    if file == self.stats_file:
                        json.dump({"total_users": 0, "total_songs": 0, "last_updated": ""}, f)
                    else:
                        json.dump({}, f)
    
    def add_user(self, user_id, username):
        try:
            with open(self.users_file, 'r') as f:
                users = json.load(f)
            
            if str(user_id) not in users:
                users[str(user_id)] = {
                    "username": username,
                    "joined": datetime.now().isoformat(),
                    "songs_downloaded": 0
                }
                
                with open(self.users_file, 'w') as f:
                    json.dump(users, f, indent=2)
                
                # Update stats
                with open(self.stats_file, 'r') as f:
                    stats = json.load(f)
                stats["total_users"] = len(users)
                stats["last_updated"] = datetime.now().isoformat()
                with open(self.stats_file, 'w') as f:
                    json.dump(stats, f, indent=2)
                
                return True
        except Exception as e:
            logger.error(f"Error adding user: {e}")
        return False
    
    def increment_songs(self, user_id):
        try:
            # Update user stats
            with open(self.users_file, 'r') as f:
                users = json.load(f)
            
            if str(user_id) in users:
                users[str(user_id)]["songs_downloaded"] = users[str(user_id)].get("songs_downloaded", 0) + 1
            
            with open(self.users_file, 'w') as f:
                json.dump(users, f, indent=2)
            
            # Update global stats
            with open(self.stats_file, 'r') as f:
                stats = json.load(f)
            stats["total_songs"] = stats.get("total_songs", 0) + 1
            stats["last_updated"] = datetime.now().isoformat()
            with open(self.stats_file, 'w') as f:
                json.dump(stats, f, indent=2)
                
        except Exception as e:
            logger.error(f"Error incrementing songs: {e}")
    
    def add_to_queue(self, user_id, song_data):
        """Add song to download queue"""
        try:
            if str(user_id) not in self.download_queue:
                self.download_queue[str(user_id)] = []
            
            self.download_queue[str(user_id)].append(song_data)
            # Keep only last 20 songs in queue
            if len(self.download_queue[str(user_id)]) > 20:
                self.download_queue[str(user_id)] = self.download_queue[str(user_id)][-20:]
            return True
        except Exception as e:
            logger.error(f"Error adding to queue: {e}")
            return False
    
    def get_queue(self, user_id):
        """Get user's download queue"""
        return self.download_queue.get(str(user_id), [])
    
    def clear_queue(self, user_id):
        """Clear user's download queue"""
        try:
            if str(user_id) in self.download_queue:
                del self.download_queue[str(user_id)]
            return True
        except:
            return False
    
    def save_to_playlist(self, user_id, song_data):
        try:
            with open(self.playlists_file, 'r') as f:
                playlists = json.load(f)
            
            user_key = str(user_id)
            if user_key not in playlists:
                playlists[user_key] = []
            
            # Add song if not already in playlist
            song_exists = any(s.get("video_id") == song_data.get("video_id") for s in playlists[user_key])
            if not song_exists:
                playlists[user_key].append(song_data)
                # Keep only last 50 songs
                if len(playlists[user_key]) > 50:
                    playlists[user_key] = playlists[user_key][-50:]
            
            with open(self.playlists_file, 'w') as f:
                json.dump(playlists, f, indent=2)
            return True
        except Exception as e:
            logger.error(f"Error saving to playlist: {e}")
            return False
    
    def get_playlist(self, user_id):
        try:
            with open(self.playlists_file, 'r') as f:
                playlists = json.load(f)
            return playlists.get(str(user_id), [])
        except:
            return []
    
    def clear_playlist(self, user_id):
        try:
            with open(self.playlists_file, 'r') as f:
                playlists = json.load(f)
            
            if str(user_id) in playlists:
                playlists[str(user_id)] = []
            
            with open(self.playlists_file, 'w') as f:
                json.dump(playlists, f, indent=2)
            return True
        except Exception as e:
            logger.error(f"Error clearing playlist: {e}")
            return False
    
    def get_all_users(self):
        try:
            with open(self.users_file, 'r') as f:
                users = json.load(f)
            return list(users.keys())
        except:
            return []
    
    def get_stats(self):
        try:
            with open(self.stats_file, 'r') as f:
                stats = json.load(f)
            return stats
        except:
            return {"total_users": 0, "total_songs": 0, "last_updated": ""}

storage = DataStorage()

# ==================== HELPER FUNCTIONS ====================
def format_views(views):
    """Format views to K/M format"""
    try:
        views_int = int(views)
        if views_int >= 1000000:
            return f"{views_int / 1000000:.1f}M".replace(".0", "")
        elif views_int >= 1000:
            return f"{views_int / 1000:.1f}K".replace(".0", "")
        else:
            return str(views_int)
    except:
        return views

def format_duration(seconds):
    """Format duration to HH:MM:SS or MM:SS"""
    try:
        seconds = int(seconds)
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        
        if hours > 0:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        else:
            return f"{minutes}:{secs:02d}"
    except:
        return "0:00"

def create_directories():
    """Create necessary directories"""
    for dir_name in ["downloads", "thumbnails"]:
        Path(dir_name).mkdir(exist_ok=True)

def cleanup_old_files():
    """Cleanup files older than 1 hour"""
    try:
        now = time.time()
        for dir_name in ["downloads", "thumbnails"]:
            dir_path = Path(dir_name)
            if dir_path.exists():
                for file in dir_path.iterdir():
                    if file.is_file() and (now - file.stat().st_mtime) > 3600:
                        file.unlink()
                        logger.info(f"Cleaned up old file: {file}")
    except Exception as e:
        logger.error(f"Error in cleanup: {e}")

def safe_delete(file_path):
    """Safely delete a file"""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            return True
    except Exception as e:
        logger.error(f"Error deleting file {file_path}: {e}")
    return False

def download_thumbnail(url, save_path):
    """Download YouTube thumbnail"""
    try:
        # Try to get highest quality thumbnail
        if "maxresdefault" not in url:
            url = url.replace("hqdefault", "maxresdefault").replace("sddefault", "maxresdefault")
        
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            with open(save_path, 'wb') as f:
                f.write(response.content)
            return True
    except Exception as e:
        logger.error(f"Error downloading thumbnail: {e}")
        # Try default URL
        try:
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                with open(save_path, 'wb') as f:
                    f.write(response.content)
                return True
        except:
            pass
    return False

def search_youtube_songs(song_name, max_results=10):
    """Search YouTube and return multiple results"""
    try:
        unique_id = str(uuid.uuid4())[:8]
        
        cmd = [
            "yt-dlp",
            "--js-runtime", "node",
            "--remote-components", "ejs:github",
            "--extractor-args", "youtube:player_client=web_embedded",
            "--dump-json",
            f"ytsearch{max_results}:{song_name}",
            "--no-warnings",
            "-q",
            "--flat-playlist"
        ]
        
        logger.info(f"Executing search: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        
        songs = []
        if result.returncode == 0 and result.stdout:
            lines = result.stdout.strip().split('\n')
            for line in lines:
                if line.strip():
                    try:
                        info = json.loads(line)
                        songs.append({
                            "title": info.get("title", "Unknown Title"),
                            "channel": info.get("uploader", "Unknown Channel"),
                            "duration": info.get("duration", 0),
                            "views": info.get("view_count", 0),
                            "thumbnail": info.get("thumbnail", ""),
                            "video_id": info.get("id", ""),
                            "webpage_url": info.get("webpage_url", "")
                        })
                    except json.JSONDecodeError:
                        continue
            
            # Sort by views if available
            try:
                songs.sort(key=lambda x: int(x.get("views", 0)), reverse=True)
            except:
                pass
        
        return songs[:max_results]
        
    except subprocess.TimeoutExpired:
        logger.error("Search timeout")
        return []
    except Exception as e:
        logger.error(f"Error searching YouTube: {e}")
        return []

def get_youtube_info(song_name):
    """Get YouTube video info for single song"""
    songs = search_youtube_songs(song_name, 1)
    return songs[0] if songs else None

def download_audio(video_url, output_path, progress_callback=None):
    """Download audio using yt-dlp CLI"""
    try:
        cmd = [
            "yt-dlp",
            "--js-runtime", "node",
            "--remote-components", "ejs:github",
            "--extractor-args", "youtube:player_client=web_embedded",
            "-f", "bestaudio",
            "--extract-audio",
            "--audio-format", "mp3",
            "--audio-quality", "0",
            "-o", output_path,
            "--newline",
            "--no-warnings",
            "--progress",
            video_url
        ]
        
        logger.info(f"Download command: {' '.join(cmd)}")
        
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        # Read progress output
        for line in process.stdout:
            line = line.strip()
            if progress_callback and "[download]" in line:
                progress_callback(line)
            logger.info(f"yt-dlp: {line}")
        
        # Wait for process to complete
        stdout, stderr = process.communicate()
        
        if process.returncode != 0:
            logger.error(f"Download failed: {stderr}")
            return False
        
        # Check if file was created
        mp3_file = output_path.replace("%(ext)s", "mp3")
        if os.path.exists(mp3_file):
            return mp3_file
        else:
            # Try to find the file with any pattern
            for file in os.listdir("downloads"):
                if file.startswith(os.path.basename(output_path).split('.')[0]):
                    return os.path.join("downloads", file)
        
        return False
        
    except Exception as e:
        logger.error(f"Error downloading audio: {e}")
        return False

def create_formatted_caption(song_info):
    """Create beautifully formatted caption with emojis"""
    title = song_info.get("title", "Unknown Title")
    channel = song_info.get("channel", "Unknown Channel")
    duration = song_info.get("duration", 0)
    views = song_info.get("views", 0)
    
    # Format duration
    duration_str = format_duration(duration)
    
    # Format views
    views_str = format_views(views)
    
    # Create artistic caption
    caption = f"""
<b>🎵 {title}</b>

<b>👤 Channel:</b> <i>{channel}</i>
<b>⏱ Duration:</b> <code>{duration_str}</code>
<b>👁 Views:</b> <code>{views_str}</code>

<blockquote>✨ <i>Premium Quality Music Download</i> ✨</blockquote>

<pre>╔══════════════════════════════╗
║   {WATERMARK_TEXT}   ║
╚══════════════════════════════╝</pre>

<b>🔥 Quality:</b> <code>320kbps MP3</code>
<b>🎨 Thumbnail:</b> <code>Original YouTube Thumbnail</code>
<b>📁 Size:</b> <code>High Quality Audio</code>
    """
    
    return caption

def send_styled_message(chat_id, text, reply_markup=None):
    """Send message with styled formatting"""
    styled_text = f"""
<pre>┌─────────────────────────────────┐
│                                 │
│   {WATERMARK_TEXT}   │
│                                 │
└─────────────────────────────────┘</pre>

{text}
    """
    return bot.send_message(chat_id, styled_text, reply_markup=reply_markup)

# ==================== BOT HANDLERS ====================
@bot.message_handler(commands=['start'])
def start_command(message):
    """Handle /start command"""
    user_id = message.from_user.id
    username = message.from_user.username or message.from_user.first_name
    
    # Add user to database
    storage.add_user(user_id, username)
    
    # Create welcome message with styling
    welcome_text = f"""
<b>✨ WELCOME TO VOID SOUL MUSIC ✨</b>

🎵 <i>Premium Music Downloader</i> 🎵

<b>📋 Available Commands:</b>

• <code>/song</code> <i>name</i> - Download a song
• <code>/search</code> <i>name</i> - Search multiple songs
• <code>/queue</code> - Show download queue
• <code>/download</code> - Download queued songs
• <code>/save</code> - Save last song
• <code>/list</code> - Show playlist
• <code>/clear</code> - Clear playlist
• <code>/help</code> - Help guide

<b>🚀 Quick Start:</b>
Just send me a song name!
    """
    
    # Create reply keyboard with emojis
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=3)
    btn1 = types.KeyboardButton("🔍 Search Song")
    btn2 = types.KeyboardButton("⬇️ Download Song")
    btn3 = types.KeyboardButton("📥 Download Queue")
    btn4 = types.KeyboardButton("💾 My Playlist")
    btn5 = types.KeyboardButton("ℹ️ Help")
    markup.add(btn1, btn2, btn3, btn4, btn5)
    
    send_styled_message(message.chat.id, welcome_text, reply_markup=markup)
    
    # Send admin notification
    if user_id != ADMIN_ID and ADMIN_ID != 0:
        try:
            admin_msg = f"""
<b>👤 New User Alert</b>

📛 Name: @{username}
🆔 ID: <code>{user_id}</code>
⏰ Time: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

🌐 Total Users: {storage.get_stats().get('total_users', 0)}
            """
            bot.send_message(ADMIN_ID, admin_msg)
        except:
            pass

@bot.message_handler(commands=['help'])
def help_command(message):
    """Handle /help command"""
    help_text = f"""
<b>📖 VOID SOUL MUSIC HELP GUIDE</b>

<b>🎯 How to Download:</b>

<b>Option 1 (Quick Download):</b>
1. Click "⬇️ Download Song" button
2. Send song name
3. Get <b>AUDIO WITH ORIGINAL THUMBNAIL</b>

<b>Option 2 (Search Multiple):</b>
1. Click "🔍 Search Song" button
2. Send song name
3. Select from multiple results
4. Queue songs for batch download

<b>🎨 Features:</b>
• <b>Original YouTube Thumbnails</b> on audio files
• <b>320kbps MP3 Quality</b>
• <b>Fast & Reliable Downloads</b>

<b>⚡ Technical Features:</b>
• 🎵 320kbps MP3 Quality
• 📥 Queue Multiple Downloads
• 💾 Save to Playlist
• ⚡ Fast & Reliable
• 👥 Multi-User Support

<b>📋 Commands:</b>
• <code>/song name</code> - Quick download
• <code>/search name</code> - Search multiple
• <code>/queue</code> - Show queue
• <code>/download</code> - Download queue
• <code>/save</code> - Save last song
• <code>/list</code> - Show playlist
• <code>/clear</code> - Clear playlist
• <code>/help</code> - This message

<b>⏱ Note:</b>
Each song takes 15-30 seconds.
Max queue: 10 songs.
    """
    
    markup = types.InlineKeyboardMarkup()
    btn_download = types.InlineKeyboardButton("⬇️ Download Now", callback_data="help_download")
    btn_search = types.InlineKeyboardButton("🔍 Search Now", callback_data="help_search")
    btn_queue = types.InlineKeyboardButton("📥 View Queue", callback_data="help_queue")
    markup.add(btn_download, btn_search, btn_queue)
    
    send_styled_message(message.chat.id, help_text, reply_markup=markup)

@bot.message_handler(commands=['song'])
def song_command(message):
    """Handle /song command for quick download"""
    if len(message.text.split()) < 2:
        bot.reply_to(message, "❌ <b>Please provide a song name!</b>\nExample: <code>/song Tere Pyaar Main</code>")
        return
    
    song_name = ' '.join(message.text.split()[1:])
    process_single_song(message, song_name)

@bot.message_handler(commands=['search'])
def search_command(message):
    """Handle /search command for multiple results"""
    if len(message.text.split()) < 2:
        bot.reply_to(message, "❌ <b>Please provide a song name to search!</b>\nExample: <code>/search Kaavish</code>")
        return
    
    song_name = ' '.join(message.text.split()[1:])
    search_and_show_results(message, song_name)

@bot.message_handler(commands=['queue'])
def queue_command(message):
    """Show user's download queue"""
    queue = storage.get_queue(message.from_user.id)
    
    if not queue:
        bot.reply_to(message, "📭 <b>Your download queue is empty!</b>\nUse /search to add songs to queue.")
        return
    
    text = f"<b>📥 Your Download Queue ({len(queue)} songs)</b>\n\n"
    
    for i, song in enumerate(queue, 1):
        title = song.get('title', 'Unknown')[:40]
        channel = song.get('channel', 'Unknown')[:25]
        duration = format_duration(song.get('duration', 0))
        views = format_views(song.get('views', 0))
        
        text += f"<b>{i}.</b> <code>{title}</code>\n"
        text += f"   👤 {channel} | ⏱ {duration} | 👁 {views}\n\n"
    
    text += f"<b>📥 Use</b> <code>/download</code> <b>to download all queued songs!</b>"
    
    markup = types.InlineKeyboardMarkup()
    btn_download = types.InlineKeyboardButton("⬇️ Download All", callback_data=f"download_queue_{message.from_user.id}")
    btn_clear = types.InlineKeyboardButton("🗑️ Clear Queue", callback_data=f"clear_queue_{message.from_user.id}")
    markup.add(btn_download, btn_clear)
    
    send_styled_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(commands=['download'])
def download_command(message):
    """Download all songs in queue"""
    queue = storage.get_queue(message.from_user.id)
    
    if not queue:
        bot.reply_to(message, "❌ <b>No songs in queue!</b>\nUse /search to add songs first.")
        return
    
    # Limit queue size
    if len(queue) > 10:
        queue = queue[:10]
        bot.reply_to(message, f"⚠️ <b>Limited to first 10 songs</b> (queue too large)")
    
    # Start downloading all songs
    thread = threading.Thread(
        target=download_queue_thread,
        args=(message.chat.id, message.from_user.id, queue)
    )
    thread.start()
    
    bot.reply_to(message, f"✅ <b>Started downloading {len(queue)} songs!</b>\nI'll send them one by one...")

@bot.message_handler(commands=['save'])
def save_command(message):
    """Save last downloaded song to playlist"""
    try:
        with open("last_songs.json", 'r') as f:
            last_songs = json.load(f)
        
        user_id = str(message.from_user.id)
        if user_id in last_songs:
            song_data = last_songs[user_id]
            if storage.save_to_playlist(message.from_user.id, song_data):
                bot.reply_to(message, f"✅ <b>Saved to playlist!</b>\n🎵 <code>{song_data.get('title', 'Unknown')}</code>")
            else:
                bot.reply_to(message, "❌ <b>Already in playlist!</b>")
        else:
            bot.reply_to(message, "❌ <b>No recent song found!</b>\nDownload a song first!")
    except:
        bot.reply_to(message, "❌ <b>No recent song found!</b>\nDownload a song first!")

@bot.message_handler(commands=['list'])
def list_command(message):
    """Show user's playlist"""
    playlist = storage.get_playlist(message.from_user.id)
    
    if not playlist:
        bot.reply_to(message, "📭 <b>Your playlist is empty!</b>\nDownload songs and use /save to add them.")
        return
    
    text = f"<b>📋 Your Playlist ({len(playlist)} songs)</b>\n\n"
    
    for i, song in enumerate(playlist[-10:], 1):  # Show last 10 songs
        title = song.get('title', 'Unknown')[:35]
        channel = song.get('channel', 'Unknown')[:20]
        duration = format_duration(song.get('duration', 0))
        
        text += f"<b>{i}.</b> <code>{title}</code>\n"
        text += f"   👤 {channel} | ⏱ {duration}\n\n"
    
    if len(playlist) > 10:
        text += f"📁 <i>... and {len(playlist) - 10} more songs</i>\n"
    
    markup = types.InlineKeyboardMarkup()
    btn_clear = types.InlineKeyboardButton("🗑️ Clear Playlist", callback_data=f"clear_playlist_{message.from_user.id}")
    markup.add(btn_clear)
    
    send_styled_message(message.chat.id, text, reply_markup=markup)

@bot.message_handler(commands=['clear'])
def clear_command(message):
    """Clear user's playlist"""
    markup = types.InlineKeyboardMarkup()
    btn_yes = types.InlineKeyboardButton("✅ Yes, Clear All", callback_data=f"clear_yes_{message.from_user.id}")
    btn_no = types.InlineKeyboardButton("❌ No, Keep Songs", callback_data=f"clear_no_{message.from_user.id}")
    markup.add(btn_yes, btn_no)
    
    bot.reply_to(message, "⚠️ <b>Are you sure you want to clear your entire playlist?</b>", reply_markup=markup)

@bot.message_handler(commands=['admin'])
def admin_command(message):
    """Admin panel"""
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "⛔ <b>Access denied!</b>")
        return
    
    stats = storage.get_stats()
    text = f"""
<b>⚡ ADMIN CONTROL PANEL</b>

<b>📊 Statistics:</b>
👥 Total Users: <code>{stats.get('total_users', 0)}</code>
🎵 Total Songs: <code>{stats.get('total_songs', 0)}</code>
📅 Last Updated: <code>{stats.get('last_updated', 'Never')}</code>

<b>🔧 Commands:</b>
• <code>/stats</code> - Detailed statistics
• <code>/broadcast</code> - Send message to all users
• <code>/cleanup</code> - Clean old files

<b>📈 System Status:</b>
🟢 Bot is running
🖥️ Active users: <code>{len(storage.get_all_users())}</code>
    """
    
    send_styled_message(message.chat.id, text)

@bot.message_handler(commands=['stats'])
def stats_command(message):
    """Detailed statistics"""
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "⛔ <b>Access denied!</b>")
        return
    
    stats = storage.get_stats()
    users = storage.get_all_users()
    
    text = f"""
<b>📊 DETAILED STATISTICS</b>

<b>🌐 Global Stats:</b>
👥 Total Users: <code>{len(users)}</code>
🎵 Total Songs: <code>{stats.get('total_songs', 0)}</code>
📅 Last Updated: <code>{stats.get('last_updated', 'Never')}</code>

<b>👤 Recent Users (last 5):</b>
"""
    
    # Get last 5 users
    try:
        with open("users.json", 'r') as f:
            users_data = json.load(f)
        
        user_list = list(users_data.items())[-5:]
        for user_id, user_info in user_list:
            username = user_info.get('username', 'Unknown')
            songs = user_info.get('songs_downloaded', 0)
            joined = user_info.get('joined', '')[:10]
            text += f"• @{username}: <code>{songs}</code> songs (since {joined})\n"
    except:
        text += "• Error loading user data\n"
    
    text += f"\n<b>💾 Storage:</b>\n📁 Downloads: <code>{len(os.listdir('downloads')) if os.path.exists('downloads') else 0}</code> files"
    text += f"\n🖼️ Thumbnails: <code>{len(os.listdir('thumbnails')) if os.path.exists('thumbnails') else 0}</code> files"
    
    send_styled_message(message.chat.id, text)

@bot.message_handler(commands=['broadcast'])
def broadcast_command(message):
    """Broadcast message to all users"""
    if message.from_user.id != ADMIN_ID:
        bot.reply_to(message, "⛔ <b>Access denied!</b>")
        return
    
    if len(message.text.split()) < 2:
        bot.reply_to(message, "❌ <b>Usage:</b> <code>/broadcast message</code>")
        return
    
    broadcast_msg = ' '.join(message.text.split()[1:])
    users = storage.get_all_users()
    
    status_msg = bot.reply_to(message, f"📢 <b>Broadcasting to {len(users)} users...</b>")
    
    success = 0
    failed = 0
    
    broadcast_text = f"""
<b>📢 Announcement from Admin:</b>

{broadcast_msg}

<pre>─────────────────────</pre>
{WATERMARK_TEXT}
    """
    
    for user_id in users:
        try:
            bot.send_message(int(user_id), broadcast_text)
            success += 1
            time.sleep(0.1)  # Avoid rate limits
        except:
            failed += 1
    
    bot.edit_message_text(
        chat_id=message.chat.id,
        message_id=status_msg.message_id,
        text=f"✅ <b>Broadcast complete!</b>\n✅ Success: <code>{success}</code>\n❌ Failed: <code>{failed}</code>"
    )

@bot.message_handler(func=lambda message: True)
def handle_text(message):
    """Handle all text messages"""
    text = message.text.strip()
    
    if text == "🔍 Search Song":
        msg = bot.reply_to(message, "🎵 <b>Please send me the song name you want to search:</b>")
        bot.register_next_step_handler(msg, handle_search_input)
    
    elif text == "⬇️ Download Song":
        # Direct download button handler
        msg = bot.reply_to(message, "🎵 <b>Please send me the song name you want to download:</b>\n\n<i>I'll download the MP3 with original thumbnail!</i>")
        bot.register_next_step_handler(msg, handle_direct_download_input)
    
    elif text == "📥 Download Queue":
        queue_command(message)
    
    elif text == "💾 My Playlist":
        list_command(message)
    
    elif text == "ℹ️ Help":
        help_command(message)
    
    elif text and not text.startswith('/'):
        # Treat as song request for direct download
        process_single_song(message, text)

def handle_direct_download_input(message):
    """Handle direct download input from button"""
    if message.text:
        process_single_song(message, message.text)

def handle_search_input(message):
    """Handle search input from button"""
    if message.text:
        search_and_show_results(message, message.text)

def search_and_show_results(message, song_name):
    """Search and show multiple results"""
    chat_id = message.chat.id
    
    # Send searching message
    status_msg = bot.send_message(chat_id, f"🔍 <b>Searching for:</b> <code>{song_name}</code>\n⏳ Please wait...")
    
    # Search in thread
    thread = threading.Thread(
        target=search_thread,
        args=(chat_id, song_name, status_msg.message_id)
    )
    thread.start()

def search_thread(chat_id, song_name, status_msg_id):
    """Thread for searching songs"""
    try:
        # Update status
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=f"🔍 <b>Searching:</b> <code>{song_name}</code>\n📡 Connecting to YouTube..."
        )
        
        # Search for songs
        songs = search_youtube_songs(song_name, 5)
        
        if not songs:
            bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=f"❌ <b>No results found for:</b> <code>{song_name}</code>"
            )
            return
        
        # Create results message
        text = f"<b>🔍 Search Results for:</b> <code>{song_name}</code>\n\n"
        
        for i, song in enumerate(songs, 1):
            title = song.get('title', 'Unknown')[:40]
            channel = song.get('channel', 'Unknown')[:25]
            duration = format_duration(song.get('duration', 0))
            views = format_views(song.get('views', 0))
            
            text += f"<b>{i}.</b> <code>{title}</code>\n"
            text += f"   👤 {channel} | ⏱ {duration} | 👁 {views}\n\n"
        
        text += f"<b>📥 Select songs to add to download queue:</b>"
        
        # Create inline keyboard with checkboxes
        markup = types.InlineKeyboardMarkup(row_width=1)
        
        for i, song in enumerate(songs, 1):
            title_short = song.get('title', 'Unknown')[:25]
            btn = types.InlineKeyboardButton(
                f"✅ {i}. {title_short}",
                callback_data=f"add_queue_{chat_id}_{i}"
            )
            markup.add(btn)
        
        # Add action buttons
        btn_select_all = types.InlineKeyboardButton("✅ Select All", callback_data=f"select_all_{chat_id}")
        btn_download_all = types.InlineKeyboardButton("⬇️ Download All", callback_data=f"download_all_{chat_id}")
        
        # ADD DIRECT DOWNLOAD FIRST RESULT BUTTON
        btn_direct_download = types.InlineKeyboardButton("🎵 Download First", callback_data=f"direct_download_{chat_id}")
        
        markup.add(btn_select_all, btn_download_all, btn_direct_download)
        
        # Store songs in temporary storage
        storage.download_queue[f"search_{chat_id}"] = songs
        
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=text,
            reply_markup=markup
        )
        
    except Exception as e:
        logger.error(f"Error in search thread: {e}")
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=f"❌ <b>Search error:</b> {str(e)[:100]}"
        )

def process_single_song(message, song_name):
    """Process single song download"""
    chat_id = message.chat.id
    
    # Send initial status
    status_msg = bot.send_message(chat_id, f"🔍 <b>Searching:</b> <code>{song_name}</code>\n⏳ Please wait...")
    
    # Start download in separate thread
    thread = threading.Thread(
        target=download_and_send_thread,
        args=(chat_id, song_name, status_msg.message_id, False)
    )
    thread.start()

def download_and_send_thread(chat_id, song_name, status_msg_id, from_queue=False):
    """Thread function for downloading and sending - sends audio with original thumbnail"""
    unique_id = str(uuid.uuid4())[:8]
    temp_files = []
    
    try:
        if not from_queue:
            # Update status
            bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=f"🔍 <b>Searching:</b> <code>{song_name}</code>\n📡 Connecting to YouTube..."
            )
            
            # Get video info
            video_info = get_youtube_info(song_name)
            if not video_info:
                bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=status_msg_id,
                    text=f"❌ <b>No results found for:</b> <code>{song_name}</code>"
                )
                return
        else:
            video_info = song_name  # In queue mode, song_name is actually the video_info dict
        
        # Update status
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=f"🎵 <b>Found:</b> <code>{video_info['title']}</code>\n👤 {video_info['channel']}\n⬇️ Downloading audio..."
        )
        
        # Download original thumbnail
        thumbnail_path = f"thumbnails/{unique_id}.jpg"
        if video_info.get('thumbnail'):
            download_thumbnail(video_info['thumbnail'], thumbnail_path)
            temp_files.append(thumbnail_path)
        
        # Download audio
        output_template = f"downloads/{unique_id}.%(ext)s"
        
        def progress_callback(line):
            """Callback for download progress"""
            try:
                if "%" in line:
                    percent = line.split("%")[0].split()[-1]
                    try:
                        percent_num = float(percent)
                        if percent_num % 10 < 0.1:  # Update every 10%
                            bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=status_msg_id,
                                text=f"⬇️ <b>Downloading:</b> <code>{video_info['title'][:30]}...</code>\n📊 Progress: <code>{percent}%</code>"
                            )
                    except:
                        pass
            except:
                pass
        
        audio_file = download_audio(video_info['webpage_url'], output_template, progress_callback)
        
        if not audio_file or not os.path.exists(audio_file):
            bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=f"❌ <b>Download failed:</b> <code>{video_info['title']}</code>"
            )
            return
        
        temp_files.append(audio_file)
        
        # Check file size
        file_size = os.path.getsize(audio_file)
        if file_size > MAX_FILE_SIZE:
            bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=f"❌ <b>File too large:</b> <code>{file_size//1024//1024}MB</code>\n⚠️ Maximum size is 50MB."
            )
            return
        
        # Update status
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=f"✅ <b>Download Complete!</b>\n🎵 <code>{video_info['title']}</code>\n📤 Sending audio with original thumbnail..."
        )
        
        # Create formatted caption
        caption = create_formatted_caption(video_info)
        
        # Send audio with original thumbnail
        markup = types.InlineKeyboardMarkup(row_width=3)
        btn_play = types.InlineKeyboardButton("▶️ Play", callback_data=f"play_{unique_id}")
        btn_save = types.InlineKeyboardButton("❤️ Save", callback_data=f"save_{unique_id}")
        btn_again = types.InlineKeyboardButton("🔁 Again", callback_data=f"again_{unique_id}")
        markup.add(btn_play, btn_save, btn_again)
        
        with open(audio_file, 'rb') as audio:
            # Use original thumbnail as cover
            thumb = None
            if os.path.exists(thumbnail_path):
                try:
                    thumb = open(thumbnail_path, 'rb')
                    logger.info(f"Using original thumbnail: {thumbnail_path}")
                except Exception as e:
                    logger.error(f"Error opening thumbnail: {e}")
            else:
                logger.error(f"Thumbnail not found: {thumbnail_path}")
            
            bot.send_audio(
                chat_id,
                audio,
                caption=caption,
                title=video_info['title'][:64],
                performer=video_info['channel'][:64],
                duration=video_info.get('duration', 0),
                thumb=thumb,
                reply_markup=markup
            )
            
            if thumb:
                thumb.close()
        
        # Update stats
        storage.increment_songs(chat_id)
        
        # Save song data for /save command
        try:
            with open("last_songs.json", 'r') as f:
                last_songs = json.load(f)
        except:
            last_songs = {}
        
        last_songs[str(chat_id)] = {
            "title": video_info['title'],
            "channel": video_info['channel'],
            "duration": video_info.get('duration', 0),
            "views": video_info.get('views', 0),
            "video_id": video_info.get('video_id', ''),
            "timestamp": datetime.now().isoformat()
        }
        
        with open("last_songs.json", 'w') as f:
            json.dump(last_songs, f, indent=2)
        
        # Update status to success
        bot.edit_message_text(
            chat_id=chat_id,
            message_id=status_msg_id,
            text=f"✅ <b>Successfully sent!</b>\n🎵 <code>{video_info['title']}</code>\n💾 Use /save to add to playlist."
        )
        
        logger.info(f"Successfully sent song to {chat_id}: {video_info['title']}")
        
    except Exception as e:
        logger.error(f"Error in download thread: {e}")
        import traceback
        traceback.print_exc()
        try:
            bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=f"❌ <b>Error processing song</b>\n⚠️ Please try again later."
            )
        except:
            pass
    
    finally:
        # Cleanup temporary files
        for file in temp_files:
            safe_delete(file)

def download_queue_thread(chat_id, user_id, queue):
    """Download all songs in queue"""
    try:
        total = len(queue)
        for i, song in enumerate(queue, 1):
            # Send status for each song
            status_msg = bot.send_message(
                chat_id,
                f"📥 <b>Downloading {i}/{total}</b>\n🎵 <code>{song['title'][:30]}...</code>\n⏳ Please wait..."
            )
            
            # Download this song
            download_and_send_thread(chat_id, song, status_msg.message_id, True)
            
            # Small delay between downloads
            time.sleep(2)
        
        # Clear queue after downloading
        storage.clear_queue(user_id)
        
        bot.send_message(
            chat_id,
            f"✅ <b>All {total} songs downloaded successfully!</b>\n📥 Queue has been cleared."
        )
        
    except Exception as e:
        logger.error(f"Error in queue thread: {e}")
        bot.send_message(chat_id, f"❌ <b>Queue download error:</b> {str(e)[:100]}")

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    """Handle inline button callbacks"""
    try:
        data = call.data
        user_id = call.from_user.id
        
        if data.startswith("play_"):
            bot.answer_callback_query(call.id, "🎶 Now playing in your music app!")
        
        elif data.startswith("save_"):
            # Save song to playlist
            try:
                with open("last_songs.json", 'r') as f:
                    last_songs = json.load(f)
                
                if str(user_id) in last_songs:
                    song_data = last_songs[str(user_id)]
                    if storage.save_to_playlist(user_id, song_data):
                        bot.answer_callback_query(call.id, "✅ Saved to playlist!")
                    else:
                        bot.answer_callback_query(call.id, "❌ Already in playlist!")
                else:
                    bot.answer_callback_query(call.id, "❌ No song to save!")
            except:
                bot.answer_callback_query(call.id, "❌ Error saving!")
        
        elif data.startswith("again_"):
            bot.answer_callback_query(call.id, "🔄 Downloading again...")
            # Find original message text
            original_text = call.message.caption or call.message.text
            # Extract song title from caption
            lines = original_text.split('\n')
            if lines and '🎵' in lines[0]:
                song_title = lines[0].replace('🎵', '').replace('<b>', '').replace('</b>', '').strip()
                bot.send_message(call.message.chat.id, f"🔁 <b>Downloading again:</b> <code>{song_title}</code>")
                process_single_song(call.message, song_title)
        
        elif data.startswith("add_queue_"):
            # Add song to queue
            parts = data.split('_')
            chat_id = parts[2]
            song_index = int(parts[3]) - 1
            
            songs = storage.download_queue.get(f"search_{chat_id}", [])
            if 0 <= song_index < len(songs):
                song = songs[song_index]
                storage.add_to_queue(user_id, song)
                bot.answer_callback_query(call.id, f"✅ Added to queue: {song['title'][:20]}")
                
                # Update button to show added
                try:
                    keyboard = call.message.reply_markup.keyboard
                    for row in keyboard:
                        for btn in row:
                            if btn.callback_data == data:
                                btn.text = f"✅ Added: {song['title'][:20]}"
                    bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=call.message.reply_markup)
                except:
                    pass
        
        elif data.startswith("select_all_"):
            chat_id = data.split('_')[2]
            songs = storage.download_queue.get(f"search_{chat_id}", [])
            
            for song in songs:
                storage.add_to_queue(user_id, song)
            
            bot.answer_callback_query(call.id, f"✅ Added all {len(songs)} songs to queue!")
        
        elif data.startswith("download_all_"):
            chat_id = data.split('_')[2]
            songs = storage.download_queue.get(f"search_{chat_id}", [])
            
            if songs:
                # Add all to queue and start download
                for song in songs:
                    storage.add_to_queue(user_id, song)
                
                queue = storage.get_queue(user_id)
                if queue:
                    # Start downloading queue
                    thread = threading.Thread(
                        target=download_queue_thread,
                        args=(chat_id, user_id, queue)
                    )
                    thread.start()
                    bot.answer_callback_query(call.id, f"✅ Started downloading {len(queue)} songs!")
                else:
                    bot.answer_callback_query(call.id, "❌ Queue is empty!")
        
        elif data.startswith("direct_download_"):
            # Direct download first result from search
            chat_id = data.split('_')[2]
            songs = storage.download_queue.get(f"search_{chat_id}", [])
            
            if songs:
                # Download first song directly
                first_song = songs[0]
                bot.answer_callback_query(call.id, f"⬇️ Downloading: {first_song['title'][:20]}")
                
                # Start download thread
                thread = threading.Thread(
                    target=download_and_send_thread,
                    args=(call.message.chat.id, first_song, None, True)
                )
                thread.start()
            else:
                bot.answer_callback_query(call.id, "❌ No songs found!")
        
        elif data.startswith("download_queue_"):
            user_id_to_download = int(data.split('_')[2])
            if user_id == user_id_to_download:
                queue = storage.get_queue(user_id)
                if queue:
                    # Start downloading queue
                    thread = threading.Thread(
                        target=download_queue_thread,
                        args=(call.message.chat.id, user_id, queue)
                    )
                    thread.start()
                    bot.answer_callback_query(call.id, f"✅ Started downloading {len(queue)} songs!")
                else:
                    bot.answer_callback_query(call.id, "❌ Queue is empty!")
        
        elif data.startswith("clear_queue_"):
            user_id_to_clear = int(data.split('_')[2])
            if user_id == user_id_to_clear:
                if storage.clear_queue(user_id):
                    bot.edit_message_text(
                        chat_id=call.message.chat.id,
                        message_id=call.message.message_id,
                        text="✅ <b>Queue cleared successfully!</b>"
                    )
                else:
                    bot.edit_message_text(
                        chat_id=call.message.chat.id,
                        message_id=call.message.message_id,
                        text="❌ <b>Failed to clear queue!</b>"
                    )
                bot.answer_callback_query(call.id)
        
        elif data.startswith("clear_playlist_"):
            user_id_to_clear = int(data.split('_')[2])
            if user_id == user_id_to_clear:
                markup = types.InlineKeyboardMarkup()
                btn_yes = types.InlineKeyboardButton("✅ Yes, Clear All", callback_data=f"clear_yes_{user_id}")
                btn_no = types.InlineKeyboardButton("❌ No, Keep Songs", callback_data=f"clear_no_{user_id}")
                markup.add(btn_yes, btn_no)
                
                bot.edit_message_text(
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    text="⚠️ <b>Are you sure you want to clear your entire playlist?</b>",
                    reply_markup=markup
                )
                bot.answer_callback_query(call.id)
        
        elif data.startswith("clear_yes_"):
            user_id_to_clear = data.split("_")[2]
            if str(user_id) == user_id_to_clear:
                if storage.clear_playlist(user_id_to_clear):
                    bot.edit_message_text(
                        chat_id=call.message.chat.id,
                        message_id=call.message.message_id,
                        text="✅ <b>Playlist cleared successfully!</b>"
                    )
                else:
                    bot.edit_message_text(
                        chat_id=call.message.chat.id,
                        message_id=call.message.message_id,
                        text="❌ <b>Failed to clear playlist!</b>"
                    )
            bot.answer_callback_query(call.id)
        
        elif data.startswith("clear_no_"):
            bot.edit_message_text(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                text="✅ <b>Playlist kept intact!</b>"
            )
            bot.answer_callback_query(call.id)
        
        elif data == "help_search":
            bot.answer_callback_query(call.id, "Opening search...")
            msg = bot.send_message(call.message.chat.id, "🎵 <b>Send me the song name you want to search:</b>")
            bot.register_next_step_handler(msg, handle_search_input)
        
        elif data == "help_download":
            bot.answer_callback_query(call.id, "Opening direct download...")
            msg = bot.send_message(call.message.chat.id, "🎵 <b>Send me the song name you want to download:</b>\n\n<i>I'll download the MP3 with original thumbnail!</i>")
            bot.register_next_step_handler(msg, handle_direct_download_input)
        
        elif data == "help_queue":
            bot.answer_callback_query(call.id, "Showing queue...")
            queue_command(call.message)
            
    except Exception as e:
        logger.error(f"Callback error: {e}")
        bot.answer_callback_query(call.id, "❌ Error processing request!")

# ==================== MAIN FUNCTION ====================
def main():
    """Main function to run the bot"""
    # Create directories
    create_directories()
    
    # Cleanup old files on startup
    cleanup_old_files()
    
    # Set bot commands
    try:
        commands = [
            types.BotCommand("start", "Start the bot"),
            types.BotCommand("song", "Download a song"),
            types.BotCommand("search", "Search multiple songs"),
            types.BotCommand("queue", "Show download queue"),
            types.BotCommand("download", "Download queued songs"),
            types.BotCommand("save", "Save last song"),
            types.BotCommand("list", "Show playlist"),
            types.BotCommand("clear", "Clear playlist"),
            types.BotCommand("help", "Show help"),
        ]
        bot.set_my_commands(commands)
        logger.info("Bot commands set successfully")
    except Exception as e:
        logger.error(f"Error setting commands: {e}")
    
    # Start message
    print("=" * 60)
    print("🎵 VOID SOUL MUSIC BOT")
    print("=" * 60)
    print(f"📁 Downloads: {os.path.abspath('downloads')}")
    print(f"📁 Thumbnails: {os.path.abspath('thumbnails')}")
    print(f"📄 Log file: {os.path.abspath('music_bot.log')}")
    print("=" * 60)
    
    # Check token
    if BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("❌ ERROR: Please replace BOT_TOKEN with your actual bot token!")
        print("Get token from @BotFather on Telegram")
        sys.exit(1)
    
    if ADMIN_ID == 0:
        print("⚠️ WARNING: ADMIN_ID is 0. Admin features disabled.")
        print("Set ADMIN_ID to your Telegram ID for admin access.")
    
    print("✅ Bot is starting...")
    print(f"✨ Bot Name: {WATERMARK_TEXT}")
    print("🎵 Feature: Audio files with original YouTube thumbnails")
    print("Press Ctrl+C to stop")
    print("=" * 60)
    
    # Start bot
    try:
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except KeyboardInterrupt:
        print("\n👋 Bot stopped by user")
    except Exception as e:
        logger.error(f"Bot error: {e}")
        print(f"❌ Bot crashed: {e}")
        print("Restarting in 5 seconds...")
        time.sleep(5)
        main()

if __name__ == "__main__":
    main()