import os
import requests
import time
import random
import string
from playwright.sync_api import sync_playwright

# ================= ENVIRONMENT VARIABLES =================
CAPMONSTER_KEY = os.getenv("CAPMONSTER_KEY", "")
TEMPMAIL_KEY = os.getenv("TEMPMAIL_KEY", "")
SITE_URL = os.getenv("SITE_URL", "https://yourwebsite.com/signup")
REFERRAL_LINK = os.getenv("REFERRAL_LINK", "https://yourwebsite.com/signup?ref=CODE")
REFERRAL_CODE = os.getenv("REFERRAL_CODE", "TESTCODE")
NUM_ACCOUNTS = int(os.getenv("NUM_ACCOUNTS", "1"))

# ================= TEMP MAIL API =================
def create_temp_email():
    """Generates a temp email. Modify this if using a different provider."""
    # Using 1secmail as a free fallback. If you have a paid API key, put it here.
    try:
        # 1secmail doesn't strictly need an API key for basic generation
        url = "https://www.1secmail.com/api/v1/?action=genRandomMailbox&count=1"
        res = requests.get(url).json()
        email = res[0]
        return email, email.split("@")[0], "1secmail.com"
    except Exception as e:
        print(f"Failed to create email: {e}")
        return None, None, None

# ================= CAPMONSTER API =================
def solve_captcha(sitekey, url):
    """Solves reCAPTCHA v2 via CapMonster Cloud."""
    if not CAPMONSTER_KEY:
        print("No CapMonster Key set, skipping CAPTCHA.")
        return None

    print("Sending CAPTCHA to CapMonster...")
    create_task_url = "https://api.capmonster.cloud/createTask"
    payload = {
        "clientKey": CAPMONSTER_KEY,
        "task": {
            "type": "RecaptchaV2TaskProxyless",
            "websiteURL": url,
            "websiteKey": sitekey
        }
    }
    
    res = requests.post(create_task_url, json=payload).json()
    if res.get("errorId") != 0:
        print(f"CapMonster Error: {res.get('errorDescription')}")
        return None
        
    task_id = res.get("taskId")
    print(f"Task created: {task_id}. Waiting for solution...")
    
    # Poll for result
    get_result_url = "https://api.capmonster.cloud/getTaskResult"
    for _ in range(30): # Max 90 seconds
        time.sleep(3)
        result_payload = {"clientKey": CAPMONSTER_KEY, "taskId": task_id}
        result_res = requests.post(get_result_url, json=result_payload).json()
        
        if result_res.get("status") == "ready":
            print("CAPTCHA Solved!")
            return result_res.get("solution", {}).get("gRecaptchaResponse")
            
    print("CAPTCHA Timeout.")
    return None

def generate_password(length=12):
    chars = string.ascii_letters + string.digits + "!@#$"
    return ''.join(random.choice(chars) for _ in range(length))

# ================= BROWSER AUTOMATION =================
def make_account(account_num):
    email, user, domain = create_temp_email()
    if not email:
        return
        
    password = generate_password()
    print(f"\n[{account_num}/{NUM_ACCOUNTS}] Creating: {email} | {password}")

    with sync_playwright() as p:
        # Launch headless browser
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        try:
            # Go to site (Using Referral link if provided)
            target_url = REFERRAL_LINK if REFERRAL_LINK else SITE_URL
            page.goto(target_url, timeout=60000)
            page.wait_for_timeout(3000) # Wait for JS to load
            
            # --- INJECT CAPTCHA TOKEN (If sitekey is known) ---
            # You must find the data-sitekey for your reCAPTCHA. 
            # You can usually find it by inspecting the page source.
            sitekey = "YOUR_GOOGLE_RECAPTCHA_SITEKEY" # <--- FILL THIS IN
            
            if sitekey != "YOUR_GOOGLE_RECAPTCHA_SITEKEY":
                token = solve_captcha(sitekey, page.url)
                if token:
                    # Inject the token into the hidden textarea
                    page.evaluate(f"""
                        document.querySelectorAll('[name="g-recaptcha-response"]').forEach(function(e) {{
                            e.style.display = 'block';
                            e.value = '{token}';
                        }});
                    """)
                    print("CAPTCHA token injected.")

            # --- FILL FORM FIELDS ---
            # WARNING: You must update these selectors to match your website!
            # You can use Chrome DevTools -> Right Click -> Inspect to find them.
            
            # Fill Email
            page.fill('input[type="email"]', email) 
            
            # Fill Password
            page.fill('input[type="password"]', password)
            
            # Fill Referral Code (If there is a specific text box for it)
            if REFERRAL_CODE:
                try:
                    ref_input = page.locator('input[name="referral"], input[name="ref_code"], #referral-code').first
                    if ref_input.is_visible(timeout=2000):
                        ref_input.fill(REFERRAL_CODE)
                        print(f"Filled referral code: {REFERRAL_CODE}")
                except:
                    print("No referral input box found, relying on URL param.")

            page.wait_for_timeout(1000)

            # --- SUBMIT FORM ---
            # Update this to click your specific submit button
            page.click('button[type="submit"]') 
            
            # Wait for network idle (successful load)
            page.wait_for_load_state("networkidle", timeout=15000)
            print("Form submitted successfully.")
            
            # Check for success (Optional: update with text that appears on successful signup)
            if "success" in page.url or "dashboard" in page.url:
                print("Account created and logged in!")
                
        except Exception as e:
            print(f"Error during browser automation: {e}")

        finally:
            browser.close()
            
    # Save to file
    with open("accounts.txt", "a") as f:
        f.write(f"{account_num}. {email}:{password}\n")

# ================= MAIN =================
if __name__ == "__main__":
    print(f"Starting generation of {NUM_ACCOUNTS} accounts...")
    
    # Ensure the file exists and starts fresh
    with open("accounts.txt", "w") as f:
        f.write("=== GENERATED ACCOUNTS ===\n\n")
        
    for i in range(1, NUM_ACCOUNTS + 1):
        make_account(i)
        time.sleep(2) # Cooldown between accounts
        
    print("\nFinished! Check the Actions tab artifacts for accounts.txt")
