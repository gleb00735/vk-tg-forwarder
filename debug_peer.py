import sys
import vk_api
import config

def main():
    try:
        config.validate_config()
    except Exception as e:
        print(f"Configuration error: {e}")
        sys.exit(1)
        
    print("Connecting to VK...")
    vk_session = vk_api.VkApi(token=config.VK_TOKEN)
    vk = vk_session.get_api()
    
    print("Fetching last 5 conversations...")
    try:
        res = vk.messages.getConversations(count=5)
        if not res or 'items' not in res:
            print("Failed to fetch conversations or empty list.")
            return
            
        for i, item in enumerate(res['items']):
            conv = item.get('conversation', {})
            peer = conv.get('peer', {})
            peer_id = peer.get('id')
            peer_type = peer.get('type')
            
            # Fetch details
            title = "Personal Chat"
            if peer_type == 'chat':
                settings = conv.get('chat_settings', {})
                title = f"Group Chat: {settings.get('title')}"
                
            push_settings = conv.get('push_settings', {})
            print(f"\n[{i+1}] {title} (ID: {peer_id})")
            print(f"    Push Settings Raw: {push_settings}")
            print(f"    Full Conversation Metadata: {conv}")
            
    except Exception as e:
        print(f"Error fetching: {e}")

if __name__ == "__main__":
    main()
