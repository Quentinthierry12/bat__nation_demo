import os
import asyncio
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables
load_dotenv()

SUPABASE_URL = os.getenv('SUPABASE_URL')
SUPABASE_KEY = os.getenv('SUPABASE_SERVICE_ROLE_KEY') or os.getenv('SUPABASE_KEY')

if not SUPABASE_URL or not SUPABASE_KEY:
    print("Error: Missing environment variables.")
    exit(1)

# Initialize Supabase
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

async def check_orphans():
    print("--- Checking Recent Calendar Mails ---")
    
    # 1. Fetch recent mails from 'calendar@secureoffice.gov'
    response = supabase.table('mails')\
        .select('*')\
        .eq('sender_address', 'calendar@secureoffice.gov')\
        .order('created_at', desc=True)\
        .limit(5)\
        .execute()
    
    mails = response.data
    if not mails:
        print("No mails found from calendar@secureoffice.gov")
        return

    for mail in mails:
        print(f"\nMail ID: {mail['id']}")
        print(f"Subject: {mail['subject']}")
        print(f"Created: {mail['created_at']}")
        
        # 2. Check for recipients
        recipients_resp = supabase.table('mail_recipients')\
            .select('*')\
            .eq('mail_id', mail['id'])\
            .execute()
        
        recipients = recipients_resp.data
        if recipients:
            for r in recipients:
                print(f"  -> Recipient: {r['recipient_address']} (Box: {r['box']}, Owner: {r['owner_user_id']})")
        else:
            print("  -> [WARNING] ORPHAN MAIL (No Recipients Found!)")

if __name__ == "__main__":
    asyncio.run(check_orphans())
