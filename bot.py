import os
import datetime
import requests
from tavily import TavilyClient

TAVILY_KEY = os.environ["TAVILY_API_KEY"]
tavily = TavilyClient(api_key=TAVILY_KEY)

LEAGUES = {
    "NBA": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
    "Serie A": "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard",
    "Premier League": "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard",
    "LaLiga": "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard"
}

def get_todays_matches():
    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d")
    matches = []
    for league_name, url in LEAGUES.items():
        try:
            res = requests.get(f"{url}?dates={today_str}", timeout=10).json()
            for event in res.get("events", []):
                comp = event["competitions"][0]
                home = comp["competitors"][0]["team"]["displayName"]
                away = comp["competitors"][1]["team"]["displayName"]
                matches.append({
                    "league": league_name,
                    "home": home,
                    "away": away,
                    "time": event["date"]
                })
        except Exception as e:
            print(f"Hiba ({league_name}): {e}")
    return matches

def gather_raw_intel(match):
    query = f"{match['home']} vs {match['away']} injury report predicted lineup manager press conference quotes"
    search_result = tavily.search(
        query=query,
        search_depth="advanced",
        max_results=7,
        days=3
    )
    
    block = f"==================================================\n"
    block += f"MECCS: [{match['league']}] {match['home']} vs {match['away']} (UTC: {match['time']})\n"
    block += f"==================================================\n\n"
    
    for r in search_result.get("results", []):
        block += f"FORRÁS: {r['title']} ({r['url']})\n"
        block += f"TARTALOM:\n{r['content']}\n"
        block += "-" * 40 + "\n"
    return block + "\n\n"

if __name__ == "__main__":
    today_label = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    matches = get_todays_matches()
    
    output_text = f"UTOLSÓ FRISSÍTÉS: {today_label}\n\n"
    
    if not matches:
        output_text += "Ma nincs kiemelt mérkőzés a listázott ligákban."
    else:
        for m in matches[:10]:
            output_text += gather_raw_intel(m)
            
    with open("napi_adat.txt", "w", encoding="utf-8") as f:
        f.write(output_text)
