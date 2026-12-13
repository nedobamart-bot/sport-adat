import os
import datetime
import requests
from tavily import TavilyClient

TAVILY_KEY = os.environ["TAVILY_API_KEY"]
tavily = TavilyClient(api_key=TAVILY_KEY)

LEAGUES = {
    "NBA": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
    "NHL": "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard",
    "NFL": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard",
    "Champions League": "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard",
    "Europa League": "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.europa/scoreboard",
    "Premier League": "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard",
    "LaLiga": "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard",
    "Serie A": "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard",
    "Bundesliga": "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/scoreboard",
    "Ligue 1": "https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard"
}

def get_espn_free_intel(summary_url):
    notes = ""
    try:
        data = requests.get(summary_url, timeout=8).json()
        for team_inj in data.get("injuries", []):
            team_name = team_inj.get("team", {}).get("displayName", "")
            for item in team_inj.get("injuries", []):
                player = item.get("athlete", {}).get("displayName", "")
                status = item.get("status", "")
                detail = item.get("details", {}).get("type", "")
                notes += f"- [ESPN Injury] {team_name}: {player} ({status} - {detail})\n"
        article = data.get("article", {})
        if article and article.get("story"):
            clean_story = article["story"].replace("<p>", "\n").replace("</p>", "")
            notes += f"\n[ESPN PREVIEW]:\n{clean_story[:2500]}\n"
    except Exception:
        pass
    return notes

def get_upcoming_matches():
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_str = now_utc.strftime("%Y%m%d")
    matches = []
    
    for league_name, url in LEAGUES.items():
        try:
            res = requests.get(f"{url}?dates={today_str}", timeout=10).json()
            for event in res.get("events", []):
                event_time = datetime.datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
                if event_time <= now_utc:
                    continue
                    
                comp = event["competitions"][0]
                home = comp["competitors"][0]["team"]["displayName"]
                away = comp["competitors"][1]["team"]["displayName"]
                
                event_id = event["id"]
                summary_url = url.replace("/scoreboard", f"/summary?event={event_id}")
                espn_notes = get_espn_free_intel(summary_url)
                
                matches.append({
                    "league": league_name,
                    "home": home,
                    "away": away,
                    "time": event["date"],
                    "espn_intel": espn_notes
                })
        except Exception as e:
            print(f"Hiba ({league_name}): {e}")
    return matches

def gather_raw_intel(match):
    today_date = datetime.datetime.now(datetime.timezone.utc).strftime("%B %d, %Y")
    extra_terms = "starting goalie injury report" if match["league"] == "NHL" else "injury report projected lineup press conference"
    query = f'"{match["home"]}" "{match["away"]}" {today_date} {extra_terms}'
    
    search_result = tavily.search(
        query=query,
        search_depth="basic",
        max_results=8,
        days=2
    )
    
    block = f"==================================================\n"
    block += f"MECCS: [{match['league']}] {match['home']} vs {match['away']} (UTC: {match['time']})\n"
    block += f"==================================================\n\n"
    
    if match["espn_intel"]:
        block += f"--- HIVATALOS ESPN ADATOK & SÉRÜLÉSEK ---\n{match['espn_intel']}\n\n"
        
    for r in search_result.get("results", []):
        block += f"FORRÁS: {r['title']} ({r['url']})\n"
        block += f"TARTALOM:\n{r['content']}\n"
        block += "-" * 40 + "\n"
    return block + "\n\n"

if __name__ == "__main__":
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    today_label = now_utc.strftime("%Y-%m-%d %H:%M UTC")
    upcoming = get_upcoming_matches()
    selected_matches = upcoming[:28]
    
    output_text = f"UTOLSÓ FRISSÍTÉS: {today_label}\n"
    output_text += f"FELDOLGOZOTT JÖVŐBELI MÉRKŐZÉSEK SZÁMA: {len(selected_matches)} (Összes hátralévő: {len(upcoming)})\n\n"
    
    if not selected_matches:
        output_text += "Jelenleg nincs hátralévő mérkőzés a listázott ligákban."
    else:
        for m in selected_matches:
            output_text += gather_raw_intel(m)
            
    with open("napi_adat.txt", "w", encoding="utf-8") as f:
        f.write(output_text)
