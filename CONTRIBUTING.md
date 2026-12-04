# How to help build jongstocken

Plain steps for Jon and Aditya (and anyone else Cole adds). Cole's part is at the bottom.

**New here?** Read [context/HOW_IT_WORKS.md](context/HOW_IT_WORKS.md) first: how the app works and where your code goes.

**The flow:** you build on your own computer → you push a branch → Cole checks it and merges → Cole puts it on the site.

You never need Cole's server. Your Claude does the technical work; you tell it what you want and try the result.

---

## 1. Check the game (any time, any device)

1. Go to **https://jongstocken.com**
2. Type the email Cole added for you.
3. Check that email for a 6-digit code and type it in.
4. You stay signed in for a month.

---

## 2. One-time setup (Mac)

On Windows? Ask Claude to translate any step.

**a. Get added to the repo.** Send Cole your GitHub username. Accept the invite email from GitHub.

**b. Install the tools.** Open Terminal and paste these one at a time:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install git gh node uv
brew install --cask docker
curl -fsSL https://claude.ai/install.sh | bash
```

Then open **Docker** from Applications once and leave it running.

**c. Sign in to GitHub and download the code:**

```bash
gh auth login                       # pick GitHub.com, HTTPS, log in with browser
gh repo clone ColeDiGregorio/jongstocken
cd jongstocken
```

**d. Make your settings file:**

```bash
cp .env.example .env
```

Open `.env` in any editor and change this one line:

```
DEV_USER_EMAIL=jon@example.com
```

Aditya uses `aditya@example.com`. (That makes your local copy treat you as you. Never share or upload `.env`.)

Optional, for the Research tabs: get a free key at https://finnhub.io and put it on the `FINNHUB_API_KEY=` line. Use your own key, not Cole's. Without one, everything else works and Research says it's off.

**e. Start your own copy of the site:**

```bash
docker compose up -d --build
docker compose exec api python -m scripts.dev_seed
```

Open **http://127.0.0.1:8000**. This is your private test copy with fake prices. Nothing you do here touches the real game.

If anything fails, start `claude` in the `jongstocken` folder and paste the error in.

---

## 3. Add something new (every time)

**1. Start fresh.** In Terminal:

```bash
cd jongstocken
git checkout main
git pull
claude
```

**2. Tell Claude what you want.** Start with this line, then describe your idea:

> Read CLAUDE.md and follow the rules. Make a new branch named YOUR-NAME/SHORT-NAME (e.g. jon/streaks). I want to add: …

Claude reads the project rules by itself. If it stops to ask you something, answer it. If it says it needs Cole's OK (for example to change a game rule), ask Cole first.

**3. Have it tested.** When Claude says it's done, say:

> Run every test and check, then give me the manual test steps.

Everything must pass. If something fails, tell Claude to fix it.

**4. Try it yourself.**

```bash
docker compose up -d --build
```

Open **http://127.0.0.1:8000** and follow Claude's manual test steps. Ask Claude to fix anything that looks wrong, then repeat steps 3 and 4.

**5. Send it to Cole.** Say:

> Push and open a pull request for Cole.

Claude gives you a link. Open it and wait a few minutes for the checks at the bottom to go green. Then text Cole the link.

**6. Done.** Cole takes it from here. Your change goes live when Cole updates the site.

### Don'ts

- Don't push to `main`. Always use your own branch (step 2 does this).
- Don't upload `.env` or any password or key.
- Don't change game rules or the core files (`backend/app/domain/`, `backend/app/db/models`, `backend/migrations/`, `backend/app/config.py`) without asking Cole.
- Don't ask Cole for server access. You don't need it.

---

## 4. Cole's part

**Once per person: add them to the repo.** GitHub → jongstocken → Settings → Collaborators → Add people → their GitHub username.

**For each pull request Jon or Aditya sends:**

1. **Check it.** Open the link, look at "Files changed", make sure the checks are green. To have Claude review it, run `claude` in your jongstocken folder and say: *Review pull request #N for bugs and rule breaks.*
2. **Try it** (optional): `gh pr checkout N`, then `docker compose up -d --build` and open http://127.0.0.1:8000. Go back after with `git checkout main`.
3. **Merge it.** On the pull request page, press **Squash and merge**.
4. **Put it on the site**, from your Mac in the jongstocken folder:

   ```bash
   git checkout main && git pull
   deploy/release.sh
   ```

   It lists every commit the server doesn't have yet and deploys only if each one is a pull request **you** merged. Anything pushed to `main` directly is shown as NOT OK and nothing goes up (GitHub's free plan can't block such pushes on a private repo, so this is the check). Then open https://jongstocken.com and check it works.

If an update breaks the site, run `claude` in your jongstocken folder, paste what you see, and ask it to help (the server steps are in context/DEPLOY.md).
