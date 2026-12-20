AI HUB — GEMINI UPGRADE
======================

FILES
-----
ai_hub.py                 Existing DSA / MasterAgent engine (unchanged)
streamlit_app.py          Updated Streamlit app with real Gemini text responses
requirements.txt           Python dependencies, including google-genai
secrets.toml.example       Safe template showing required Streamlit Secrets
.gitignore                 Excludes local secrets and Python cache files

LOCAL SETUP (WINDOWS)
---------------------
1. Put all project files in the same project folder.
2. Open PowerShell in that folder.
3. Install packages:
      python -m pip install -r requirements.txt
4. Create folder: .streamlit
5. Inside it, create file: secrets.toml
6. Add these two lines (replace the placeholder with your own key):
      GEMINI_API_KEY = "YOUR_KEY_HERE"
      GEMINI_MODEL = "gemini-3.5-flash-lite"
7. Run:
      python -m streamlit run streamlit_app.py

STREAMLIT COMMUNITY CLOUD
-------------------------
1. Open your deployed app in Streamlit Community Cloud.
2. Open App menu / Manage app, then Settings → Secrets.
3. Paste the same two TOML lines there, using your own API key.
4. Save. Streamlit will restart/redeploy the app.
5. Do NOT put the real key in GitHub, source code, screenshots, or chat.

GETTING A GEMINI API KEY
------------------------
Open https://aistudio.google.com/ and create an API key.
Check the model and quota available to your Google AI Studio project.
Free access and request limits depend on account/project eligibility and can change.
Do not assume unlimited free requests.

GITHUB UPDATE
-------------
Upload/replace these files in the SAME GitHub repository used by Streamlit:
- streamlit_app.py
- requirements.txt
- README_SETUP.txt (optional documentation)
- .gitignore
- secrets.toml.example
Keep ai_hub.py in the repository; it is included in this package unchanged.
Do not upload .streamlit/secrets.toml or any real API key.

WHAT IS REAL AI NOW?
--------------------
All seven agent categories call Gemini for their text response: Image, Video,
Code, Writing, Research, Marketing and Design. The image/video visual preview
still uses a separate external image-preview service; Gemini supplies the
creative direction/storyboard text, not the actual image/video file.

NEXT PHASES
-----------
After the Gemini API is configured and tested, add authentication, database,
persistent chat history, and voice input/output. These require database/auth
configuration and should be tested separately rather than silently simulated.


SUPABASE LOGIN + SAVED CHAT HISTORY
-----------------------------------
This updated build adds Supabase email/password authentication and saves each
Gemini agent response in public.chat_history for the signed-in user.

1. In Streamlit Cloud → App → Settings → Secrets, keep the existing Gemini
   entries and add:
      SUPABASE_URL = "https://YOUR_PROJECT_ID.supabase.co"
      SUPABASE_KEY = "sb_publishable_YOUR_PUBLISHABLE_KEY"
   Use the Supabase Publishable key (sb_publishable_...). Never use or expose
   the Supabase Secret key (sb_secret_...).

2. The Supabase project must already contain public.chat_history with columns:
   id, user_id, prompt, response, agent_name, created_at, with RLS enabled and
   a policy restricting authenticated users to auth.uid() = user_id.
   The app supplies user_id on insert and reads rows under the signed-in session.

3. In Supabase Authentication → Sign In / Providers, enable Email.
   If email confirmation is enabled, new users must click the confirmation
   link sent to their email before logging in.

4. Replace streamlit_app.py and requirements.txt in the existing GitHub repo
   with the versions in this package. Keep ai_hub.py in the same repository.
   Commit the changes. Streamlit Cloud will install supabase-py and redeploy.

5. Open the live app. It should show Login / Sign up. Create an account, log in,
   send a message in Chat or run an agent in Workspace, then open History.
   Chat responses are stored in Supabase; local DSA prompt history remains local.

Security:
- Do not upload .streamlit/secrets.toml to GitHub.
- Do not put Gemini or Supabase keys in Python source code.
- The Publishable key is intended for client/server app use with RLS policies;
  the Secret key bypasses RLS and must never be placed in this app's Secrets.
