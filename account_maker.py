import os
import requests
import time
import random
import string
from playwright.sync_api import sync_playwright

# ================= ENVIRONMENT VARIABLES =================
CAPMONSTER_KEY = os.getenv("CAPMONSTER_KEY", "")
NUM_ACCOUNTS = int(os.getenv("NUM_ACCOUNTS", "1"))
SITE_URL = "https://discord.com/register"

# ================= TEMP MAIL API =================
def create_temp_email():
    try:
        url = "https://www.1secmail.com/api/v1/?action=genRandomMailbox&count=1"
        res = requests.get(url).json()
        email = res[0]
        return email
    except Exception as e:
        print(f"Failed to create email: {e}")
        return None

# ================= CAPMONSTER (FUNCAPTCHA) =================
def solve_funcaptcha(public_key, url):
    """Solves Arkose Labs FunCaptcha via CapMonster Cloud (used by Discord)."""
    if not CAPMONSTER_KEY:
        print("No CapMonster Key set, skipping CAPTCHA.")
        return None

    print("Sending FunCaptcha to CapMonster...")
    create_task_url = "https://api.capmonster.cloud/createTask"
    payload = {
        "clientKey": CAPMONSTER_KEY,
        "task": {
            "type": "FunCaptchaTaskProxyless",
            "websiteURL": url,
            "websitePublicKey": public_key
        }
    }
    
    res = requests.post(create_task_url, json=payload).json()
    if res.get("errorId") != 0:
        print(f"CapMonster Error: {res.get('errorDescription')}")
        return None
        
    task_id = res.get("taskId")
    print(f"Task created: {task_id}. Waiting for solution...")
    
    get_result_url = "https://api.capmonster.cloud/getTaskResult"
    for _ in range(40): # Max 120 seconds
        time.sleep(3)
        result_payload = {"clientKey": CAPMONSTER_KEY, "taskId": task_id}
        result_res = requests.post(get_result_url, json=result_payload).json()
        
        if result_res.get("status") == "ready":
            print("CAPTCHA Solved!")
            return result_res.get("solution", {}).get("token")
            
    print("CAPTCHA Timeout.")
    return None

def generate_random_string(length=10):
    return ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(length))

def generate_password(length=14):
    chars = string.ascii_letters + string.digits + "!@#$"
    return ''.join(random.choice(chars) for _ in range(length))

# ================= BROWSER AUTOMATION =================
def make_account(account_num):
    email = create_temp_email()
    if not email:
        return
        
    password = generate_password()
    username = f"user_{generate_random_string()}"
    print(f"\n[{account_num}/{NUM_ACCOUNTS}] Creating: {email} | {username} | {password}")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            page.goto(SITE_URL, timeout=60000)
            page.wait_for_timeout(3000)
            
            # Fill Email
            page.get_by_label("Email").fill(email)
            
            # Fill Username (Discord requires a display name)
            page.get_by_label("Username").fill(username)
            
            # Fill Password
            page.get_by_label("Password").fill(password)
            
            # Fill Date of Birth (Example: Random between 1990 and 2000)
            page.locator('div[class*="month"] select').select_option(str(random.randint(1, 12)))
            page.locator('div[class*="day"] select').select_option(str(random.randint(1, 28)))
            page.locator('div[class*="year"] select').select_option(str(random.randint(1990, 2000)))

            # Solve CAPTCHA
            # NOTE: Discord's Arkose public key changes, but this is the standard fallback for their web register
            arkose_key = "476068BF-9607-4799-B53D-966BE98E2B81" 
            token = solve_funcaptcha(arkose_key, page.url)
            
            if token:
                # Inject the FunCaptcha token into the hidden input
                page.evaluate(f"""
                    document.querySelectorAll('input[name="fc-token"]').forEach(function(e) {{
                        e.value = '{token}';
                    }});
                """)
                print("FunCaptcha token injected.")

            # Click Register
            page.get_by_role("button", name="Continue").click()
            page.wait_for_timeout(5000)

            # Check if we hit a phone verification wall or success
            if "phone" in page.url:
                print("Account hit phone verification wall. Needs real phone number.")
            else:
                print("Account submitted successfully.")

        except Exception as e:
            print(f"Error during browser automation: {e}")

        finally:
            browser.close()
            
    # Save to file
    with open("accounts.txt", "a") as f:
        f.write(f"{account_num}. {email}:{password} | User: {username}\n")

# ================= MAIN =================
if __name__ == "__main__":
    print(f"Starting generation of {NUM_ACCOUNTS} accounts...")
    
    with open("accounts.txt", "w") as f:
        f.write("=== GENERATED ACCOUNTS ===\n\n")
        
    for i in range(1, NUM_ACCOUNTS + 1):
        make_account(i)
        time.sleep(3) # Cooldown between accounts
        
    print("\nFinished! Check the Actions tab artifacts for accounts.txt")
