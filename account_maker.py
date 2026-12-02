import os
import requests
import time
import random
import string
import getpass
from playwright.sync_api import sync_playwright

# ================= INTERACTIVE MENU =================
print("==========================================")
print("      Discord Account Creator Menu")
print("==========================================")

while True:
    try:
        num_input = input("How many accounts would you like to create? ")
        NUM_ACCOUNTS = int(num_input)
        if NUM_ACCOUNTS > 0:
            break
        else:
            print("Please enter a positive number.")
    except ValueError:
        print("Invalid input. Please enter a number.")

# Prompt for CapMonster Key if not in environment
CAPMONSTER_KEY = os.getenv("CAPMONSTER_KEY", "")
if not CAPMONSTER_KEY:
    CAPMONSTER_KEY = getpass.getpass("Enter your CapMonster API Key (input hidden): ")

print(f"\nStarting generation of {NUM_ACCOUNTS} accounts...\n")

# ================= CONFIGURATION =================
SITE_URL = "https://discord.com/register"

# YOUR BROWSERLESS TOKEN (Hardcoded as requested)
# Note: You pasted "2VjlRb…" which is incomplete. Paste the full token below.
BROWSERLESS_TOKEN = "2VjlRb…" 

# ================= TEMP MAIL API =================
def create_temp_email():
    try:
        url = "https://www.1secmail.com/api/v1/?action=genRandomMailbox&count=1"
        res = requests.get(url, timeout=10).json()
        return res[0]
    except Exception as e:
        print(f"Failed to create email: {e}")
        return None

# ================= CAPMONSTER (FUNCAPTCHA) =================
def solve_funcaptcha(public_key, url):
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
    
    res = requests.post(create_task_url, json=payload, timeout=15).json()
    if res.get("errorId") != 0:
        print(f"CapMonster Error: {res.get('errorDescription')}")
        return None
        
    task_id = res.get("taskId")
    print(f"Task created: {task_id}. Waiting for solution...")
    
    get_result_url = "https://api.capmonster.cloud/getTaskResult"
    for _ in range(40): # Max 120 seconds
        time.sleep(3)
        result_payload = {"clientKey": CAPMONSTER_KEY, "taskId": task_id}
        result_res = requests.post(get_result_url, json=result_payload, timeout=15).json()
        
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
    print(f"[{account_num}/{NUM_ACCOUNTS}] Creating: {email} | {username} | {password}")

    with sync_playwright() as p:
        browser = None
        context = None
        page = None

        # --- CONNECT TO BROWSERLESS ---
        print("Connecting to Browserless Remote Browser...")
        # Using WebSocket (CDP) for full automation, not the REST screenshot API
        browser_wss_url = f"wss://production-sfo.browserless.io?token={BROWSERLESS_TOKEN}"
        
        try:
            browser = p.chromium.connect_over_cdp(browser_wss_url)
            if browser.contexts:
                context = browser.contexts[0]
            else:
                context = browser.new_context()
            page = context.new_page()
        except Exception as e:
            print(f"Failed to connect to Browserless: {e}")
            return

        try:
            page.goto(SITE_URL, timeout=60000)
            page.wait_for_timeout(3000)
            
            # Fill Form
            page.get_by_label("Email").fill(email)
            page.get_by_label("Username").fill(username)
            page.get_by_label("Password").fill(password)
            
            # Fill Date of Birth (Random)
            page.locator('div[class*="month"] select').select_option(str(random.randint(1, 12)))
            page.locator('div[class*="day"] select').select_option(str(random.randint(1, 28)))
            page.locator('div[class*="year"] select').select_option(str(random.randint(1990, 2000)))

            # Solve CAPTCHA
            arkose_key = "476068BF-9607-4799-B53D-966BE98E2B81" 
            token = solve_funcaptcha(arkose_key, page.url)
            
            if token:
                # Inject the token
                page.evaluate(f"""
                    document.querySelectorAll('input[name="fc-token"]').forEach(function(e) {{
                        e.value = '{token}';
                    }});
                """)
                print("FunCaptcha token injected.")

            # Click Register
            page.get_by_role("button", name="Continue").click()
            page.wait_for_timeout(5000)

            if "phone" in page.url:
                print("Account hit phone verification wall.")
            else:
                print("Account submitted successfully.")

        except Exception as e:
            print(f"Error during browser automation: {e}")
        finally:
            # Clean up the remote session
            if page:
                page.close()
            if context:
                context.close()
            
    # Save to file
    with open("accounts.txt", "a") as f:
        f.write(f"{account_num}. {email}:{password} | User: {username}\n")

# ================= MAIN EXECUTION =================
if __name__ == "__main__":
    with open("accounts.txt", "w") as f:
        f.write("=== GENERATED ACCOUNTS ===\n\n")
        
    for i in range(1, NUM_ACCOUNTS + 1):
        make_account(i)
        time.sleep(3) # Cooldown between accounts
        
    print("\nFinished! Check accounts.txt for the results.")
