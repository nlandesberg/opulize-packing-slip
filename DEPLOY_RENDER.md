# Deploy to Render (No GitHub Required)

## Quick Start (5 minutes)

### Step 1: Prepare files

Download these 4 files to a folder on your computer:
- `packing_slip_server.py`
- `enlarge_packing_slip.py`
- `requirements.txt`
- `render.yaml`

### Step 2: Create ZIP file

1. Select all 4 files
2. Right-click → "Compress" (Mac) or "Send to → Compressed folder" (Windows)
3. Name it `opulize-labels.zip`

### Step 3: Deploy to Render

1. Go to [render.com](https://render.com) and create free account
2. Click **"New +"** → **"Blueprint"**
3. **Drag your ZIP file** into the upload area
4. Render reads the `render.yaml` and auto-fills everything
5. Click **"Apply"**
6. Wait 2-3 minutes for deployment

### Step 4: Get your URL

Once deployed (green "Live" status), you'll see:
```
https://opulize-labels.onrender.com
```

Send that link to your team. Done.

---

## Alternative: Manual Setup (if Blueprint doesn't work)

1. Click **"New +"** → **"Web Service"**
2. Choose **"Public Git Repository"** → click **"Build from a public repo"** 
3. At bottom, click **"Or deploy without Git"**
4. Upload your 4 files
5. Fill in:
   - Name: `opulize-labels`
   - Runtime: `Python 3`
   - Build: `pip install -r requirements.txt`
   - Start: `gunicorn -b 0.0.0.0:$PORT packing_slip_server:app`
6. Click **"Deploy Web Service"**

---

## Using the deployed service

Team opens the URL → drag PDFs → download enlarged versions.

**Free tier:** Service sleeps after 15min idle. First request after sleep takes 30sec to wake.  
**Always-on:** £6/month upgrades to paid tier (no sleep).

---

## Updating the code later

1. Render dashboard → your service → **Settings** tab
2. Scroll to **Manual Deploy**
3. Click **"Clear build cache & deploy"**
4. Upload new files

---

## Troubleshooting

**Can't find Blueprint option?**
→ Use "Alternative: Manual Setup" instead

**Build fails?**
→ Check Logs tab in Render, send me the error

**URL shows "Application Error"?**
→ Click Logs, screenshot the error, send to me

**Service won't wake from sleep?**
→ Free tier limitation. Upgrade to Starter ($7/mo) or just wait 30sec on first load
