# Case Files: auto-updating true crime archive

Folder layout
- index.html        the website (reads data/cases.json)
- data/cases.json   the database (46 cases to start, grows daily)
- scripts/update.py daily job: Google News headlines -> Gemini (free tier) -> new cases + trending score (Google Trends)
- .github/workflows/daily.yml  runs the job every day

Setup (all free)
1. Create a GitHub repo and upload this whole folder.
2. Get a free Gemini API key at https://aistudio.google.com/apikey
3. Repo > Settings > Secrets and variables > Actions > New secret: GEMINI_API_KEY
4. Repo > Settings > Actions > General > tick "Allow GitHub Actions to create and approve pull requests"
5. Repo > Settings > Pages > deploy from branch main, folder /root. Your site goes live.
6. Actions tab > "Daily case update" > Run workflow to test.

Access: Settings > Collaborators to give people edit rights. Each day the bot opens a pull request; review it, then Merge to publish.

Notes
- If Gemini says the model is not found, set a repo variable or edit MODEL in update.py to a current free model.
- Google Trends has no official API; the pytrends library is unofficial and may be rate limited. The job still works without it.
- These are real victims. The PR review step is there so a human checks AI summaries against the source link.
