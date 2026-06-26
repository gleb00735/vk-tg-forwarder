import time
import html
import requests
import vk_api
from vk_api.longpoll import VkLongPoll, VkEventType

import config

# Cache for users and chats to reduce API requests
user_cache = {}
chat_cache = {}
my_vk_id = None

def get_sender_name(vk, user_id):
    """
    Fetch the sender's name from VK API, using a cache to avoid repeated requests.
    """
    if user_id in user_cache:
        return user_cache[user_id]
    
    # Negative ID means a community (group/public page)
    if user_id < 0:
        group_id = abs(user_id)
        try:
            res = vk.groups.getById(group_ids=group_id)
            if res:
                name = res[0].get('name', f"Group {group_id}")
                user_cache[user_id] = name
                return name
        except Exception as e:
            print(f"Error fetching group name for {group_id}: {e}")
        return f"Group {group_id}"

    try:
        res = vk.users.get(user_ids=user_id)
        if res:
            name = f"{res[0].get('first_name', '')} {res[0].get('last_name', '')}".strip()
            if not name:
                name = f"User {user_id}"
            user_cache[user_id] = name
            return name
    except Exception as e:
        print(f"Error fetching user name for {user_id}: {e}")
    
    return f"User {user_id}"

def get_chat_title(vk, peer_id):
    """
    Fetch the title of a group chat, using a cache.
    """
    if peer_id in chat_cache:
        return chat_cache[peer_id]
    
    try:
        res = vk.messages.getConversationsById(peer_ids=peer_id)
        if res and res.get('items'):
            settings = res['items'][0].get('chat_settings')
            if settings:
                title = settings.get('title', f"Chat {peer_id}")
                chat_cache[peer_id] = title
                return title
    except Exception as e:
        print(f"Error fetching chat title for peer {peer_id}: {e}")
        
    return f"Chat {peer_id}"

def format_message(vk, msg, level=0):
    """
    Recursively formats a VK message including attachments, replies, and forwarded messages.
    Returns: (formatted_text, list_of_photo_urls)
    """
    text = msg.get('text', '')
    attachments = msg.get('attachments', [])
    
    indent = "  " * level
    prefix = f"{indent}↳ " if level > 0 else ""
    
    formatted_lines = []
    
    # 1. Format body text
    escaped_text = html.escape(text)
    if escaped_text:
        formatted_lines.append(f"{prefix}{escaped_text}")
        
    # 2. Process attachments
    photo_urls = []
    for att in attachments:
        att_type = att.get('type')
        if att_type == 'photo':
            sizes = att['photo'].get('sizes', [])
            if sizes:
                # Find the largest image size available
                largest = max(sizes, key=lambda x: x.get('width', 0) * x.get('height', 0))
                photo_urls.append(largest['url'])
                formatted_lines.append(f"{prefix}🖼️ <i>[Фотография]</i>")
        elif att_type == 'audio_message':
            voice_url = att['audio_message'].get('link_ogg') or att['audio_message'].get('link_mp3')
            duration = att['audio_message'].get('duration', 0)
            formatted_lines.append(f"{prefix}🎙️ <i>[Голосовое сообщение, {duration}с]</i> — <a href=\"{voice_url}\">Слушать</a>")
        elif att_type == 'doc':
            doc_url = att['doc'].get('url')
            title = html.escape(att['doc'].get('title', 'Файл'))
            formatted_lines.append(f"{prefix}📄 <i>[Документ: {title}]</i> — <a href=\"{doc_url}\">Скачать</a>")
        elif att_type == 'sticker':
            sticker_images = att['sticker'].get('images', [])
            if sticker_images:
                # Medium size sticker URL
                sticker_url = sticker_images[min(len(sticker_images)-1, 2)]['url']
                photo_urls.append(sticker_url)
            formatted_lines.append(f"{prefix}🧸 <i>[Стикер]</i>")
        elif att_type == 'video':
            video_title = html.escape(att['video'].get('title', 'Видео'))
            formatted_lines.append(f"{prefix}🎥 <i>[Видео: {video_title}]</i>")
        elif att_type == 'link':
            link_title = html.escape(att['link'].get('title', 'Ссылка'))
            link_url = att['link'].get('url')
            formatted_lines.append(f"{prefix}🔗 <i>[Ссылка: <a href=\"{link_url}\">{link_title}</a>]</i>")
        elif att_type == 'wall':
            # Post on the wall
            wall_id = att['wall'].get('id')
            from_id = att['wall'].get('from_id')
            formatted_lines.append(f"{prefix}📰 <i>[Запись на стене]</i> — <a href=\"https://vk.com/wall{from_id}_{wall_id}\">Открыть</a>")
        else:
            formatted_lines.append(f"{prefix}📎 <i>[Вложение: {att_type}]</i>")
            
    # 3. Handle reply message
    reply_msg = msg.get('reply_message')
    if reply_msg:
        reply_sender_id = reply_msg.get('from_id')
        reply_sender = get_sender_name(vk, reply_sender_id)
        formatted_lines.append(f"\n{indent}💬 <b>Ответ на сообщение от {reply_sender}:</b>")
        r_text, r_photos = format_message(vk, reply_msg, level + 1)
        formatted_lines.append(r_text)
        photo_urls.extend(r_photos)
        
    # 4. Handle forwarded messages
    fwd_messages = msg.get('fwd_messages', [])
    if fwd_messages:
        formatted_lines.append(f"\n{indent}📤 <b>Пересланные сообщения:</b>")
        for fwd in fwd_messages:
            fwd_sender_id = fwd.get('from_id')
            fwd_sender = get_sender_name(vk, fwd_sender_id)
            formatted_lines.append(f"{indent}<b>{fwd_sender}:</b>")
            fwd_text, fwd_photos = format_message(vk, fwd, level + 1)
            formatted_lines.append(fwd_text)
            photo_urls.extend(fwd_photos)
            
    return "\n".join(formatted_lines), photo_urls

def send_to_telegram(text, photo_urls=None):
    """
    Sends a message to the specified Telegram Chat using the Telegram Bot API.
    Uses HTML formatting.
    """
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
    
    # If we have photo URLs, embed the first one as a zero-width space link
    # so Telegram automatically displays it as a preview.
    if photo_urls and len(photo_urls) > 0:
        text = f'<a href="{photo_urls[0]}">&#8203;</a>' + text
        
    payload = {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code != 200:
            print(f"Error sending to Telegram: {response.status_code} - {response.text}")
        else:
            print("Successfully forwarded message to Telegram.")
    except Exception as e:
        print(f"Exception while sending to Telegram: {e}")

def is_muted(vk, peer_id):
    """
    Check if notifications are disabled/muted for the given conversation (peer_id).
    Returns True if muted (either forever or until a future timestamp), False otherwise.
    """
    try:
        res = vk.messages.getConversationsById(peer_ids=peer_id)
        if res and res.get('items'):
            conv = res['items'][0]
            push_settings = conv.get('push_settings')
            if push_settings:
                # Check if notifications are disabled forever
                if push_settings.get('disabled_forever') is True:
                    return True
                
                # Check if notifications are set to silent (no sound)
                if push_settings.get('no_sound') is True:
                    return True
                
                # Check if notifications are disabled until a future timestamp
                disabled_until = push_settings.get('disabled_until', 0)
                current_time = int(time.time())
                if disabled_until == -1:
                    return True
                elif disabled_until > current_time:
                    return True
    except Exception as e:
        print(f"Error checking mute settings for peer {peer_id}: {e}")
    return False

def process_new_message(vk, message_id, peer_id):
    """
    Retrieves full message details from VK API and forwards them to Telegram.
    """
    try:
        # Retrieve full message object (including attachments and fwd_messages)
        res = vk.messages.getById(message_ids=message_id)
        if not res or not res.get('items'):
            return
        
        msg = res['items'][0]
        
        # Check if the user is mentioned in this message
        user_is_mentioned = False
        if my_vk_id:
            mention_pattern = f"[id{my_vk_id}|"
            if mention_pattern in msg.get('text', ''):
                user_is_mentioned = True
                
        # Check if notifications for this conversation are muted (only if not mentioned)
        if not user_is_mentioned and is_muted(vk, peer_id):
            print(f"Conversation {peer_id} is muted and user is not mentioned. Skipping forwarding.")
            return
        sender_id = msg.get('from_id')
        
        # Avoid forwarding messages sent by the user themselves
        # (Wait, if they want notifications on phone, they only need incoming ones.
        # vk_api's longpoll event.to_me check already filters this, but double checking is good).
        
        sender_name = get_sender_name(vk, sender_id)
        formatted_content, photo_urls = format_message(vk, msg)
        
        # Detect if chat or personal message
        is_chat = peer_id > 2000000000
        
        if is_chat:
            chat_title = get_chat_title(vk, peer_id)
            tg_message = (
                f"👥 <b>В чате «{chat_title}»</b>\n"
                f"👤 <b>От:</b> {sender_name}\n\n"
                f"{formatted_content}"
            )
        else:
            tg_message = (
                f"💬 <b>Новое личное сообщение</b>\n"
                f"👤 <b>От:</b> {sender_name}\n\n"
                f"{formatted_content}"
            )
            
        send_to_telegram(tg_message, photo_urls)
        
    except Exception as e:
        print(f"Error processing message {message_id}: {e}")

def main():
    config.validate_config()
    print("Configuration verified. Initializing VK session...")
    
    global my_vk_id
    
    while True:
        try:
            vk_session = vk_api.VkApi(token=config.VK_TOKEN)
            vk = vk_session.get_api()
            
            # Fetch our own VK user ID for mention checking
            try:
                my_user = vk.users.get()
                if my_user:
                    my_vk_id = my_user[0]['id']
                    print(f"Successfully authenticated. Your VK ID: {my_vk_id}")
            except Exception as e:
                print(f"Warning: Could not fetch user ID: {e}")
            
            # Start listening to Long Poll
            # mode=2 yields additional message attachment info, but we use messages.getById
            # to be 100% sure we get all details.
            longpoll = VkLongPoll(vk_session)
            print("Listening to VK User Long Poll events...")
            
            for event in longpoll.listen():
                # Check for a new message that is incoming
                if event.type == VkEventType.MESSAGE_NEW and event.to_me:
                    print(f"New message detected (ID: {event.message_id}). Fetching details...")
                    process_new_message(vk, event.message_id, event.peer_id)
                    
        except vk_api.exceptions.ApiError as api_err:
            print(f"VK API Error: {api_err}")
            print("Reconnecting in 10 seconds...")
            time.sleep(10)
        except requests.exceptions.RequestException as req_err:
            print(f"Network error: {req_err}")
            print("Reconnecting in 10 seconds...")
            time.sleep(10)
        except Exception as e:
            print(f"Unexpected error: {e}")
            print("Restarting script loop in 15 seconds...")
            time.sleep(15)

if __name__ == "__main__":
    main()
