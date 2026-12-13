import os
import datetime
import requests
from tavily import TavilyClient

TAVILY_KEY = os.environ["TAVILY_API_KEY"]
ODDS_KEY = os.environ.get("ODDS_API_KEY", "")
tavily = TavilyClient(api_key=TAVILY_KEY)

LEAGUES = {
    "NBA": {"espn": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard", "odds_sport": "basketball_nba"},
    "NHL": {"espn": "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard", "odds_sport": "icehockey_nhl"},
    "NFL": {"espn": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard", "odds_sport": "americanfootball_nfl"},
    "Champions League": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard", "odds_sport": "soccer_uefa_champs_league"},
    "Europa League": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.europa/scoreboard", "odds_sport": "soccer_uefa_europa_league"},
    "Premier League": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard", "odds_sport": "soccer_epl"},
    "LaLiga": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard", "odds_sport": "soccer_spain_la_liga"},
    "Serie A": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard", "odds_sport": "soccer_italy_serie_a"},
    "Bundesliga": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/scoreboard", "odds_sport": "soccer_germany_bundesliga"},
    "Ligue 1": {"espn": "https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard", "odds_sport": "soccer_france_ligue_one"}
}

def calculate_no_vig(outcomes):
    """Pinnacle szorzókból kiszámolja a valós esélyt (%) és a Fair Odds-ot"""
    implied_probs = [1.0 / o["price"] for o in outcomes if o.get("price", 0) > 1.0]
    total_prob = sum(implied_probs)
    if total_prob <= 0:
        return []
    results = []
    for o in outcomes:
        price = o.get("price", 0)
        if price > 1.0:
            true_prob = (1.0 / price) / total_prob
            fair_odds = round(1.0 / true_prob, 3)
            point_str = f" ({o['point']})" if "point" in o else ""
            results.append(f"{o['name']}{point_str}: Valós esély {round(true_prob*100, 1)}% | Fair: {fair_odds}")
    return results

def get_market_odds(sport_key):
    if not ODDS_KEY or not sport_key:
        return {}
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
    params = {
        "apiKey": ODDS_KEY,
        "regions": "eu",
        "markets": "h2h,spreads,totals",
        "oddsFormat": "decimal"
    }
    odds_map = {}
    try:
        res = requests.get(url, params=params, timeout=10)
        if res.status_code == 200:
            for game in res.json():
                home = game.get("home_team", "")
                away = game.get("away_team", "")
                bookmakers = game.get("bookmakers", [])
                if not bookmakers:
                    continue
                
                pinnacle = next((b for b in bookmakers if b["key"] == "pinnacle"), None)
                soft_bm = next((b for b in bookmakers if b["key"] != "pinnacle"), bookmakers[0])
                
                lines = []
                if pinnacle:
                    lines.append("PINNACLE NO-VIG (Éles piaci referencia):")
                    for m in pinnacle.get("markets", []):
                        no_vig_str = " | ".join(calculate_no_vig(m.get("outcomes", [])))
                        lines.append(f"  - {m['key'].upper()}: {no_vig_str}")
                
                lines.append(f"LEGJOBB ELÉRHETŐ PIACI ÁR ({soft_bm['title']}):")
                for m in soft_bm.get("markets", []):
                    outcomes = [f"{o['name']} ({o.get('point', '')}): {o['price']}" for o in m["outcomes"]]
                    lines.append(f"  - {m['key'].upper()}: " + " | ".join(outcomes))
                
                odds_map[f"{home} vs {away}".lower()] = "\n".join(lines)
    except Exception as e:
        print(f"Odds API hiba ({sport_key}): {e}")
    return odds_map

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
    
    for league_name, cfg in LEAGUES.items():
        try:
            res = requests.get(f"{cfg['espn']}?dates={today_str}", timeout=10).json()
            events = res.get("events", [])
            if not events:
                continue
            
            league_odds = get_market_odds(cfg["odds_sport"])
            
            for event in events:
                event_time = datetime.datetime.fromisoformat(event["date"].replace("Z", "+00:00"))
                if event_time <= now_utc:
                    continue
                    
                comp = event["competitions"][0]
                home = comp["competitors"][0]["team"]["displayName"]
                away = comp["competitors"][1]["team"]["displayName"]
                
                event_id = event["id"]
                summary_url = cfg["espn"].replace("/scoreboard", f"/summary?event={event_id}")
                espn_notes = get_espn_free_intel(summary_url)
                
                matched_odds = ""
                for k, v in league_odds.items():
                    if home.split()[-1].lower() in k or away.split()[-1].lower() in k:
                        matched_odds = v
                        break
                
                matches.append({
                    "league": league_name,
                    "home": home,
                    "away": away,
                    "time": event["date"],
                    "espn_intel": espn_notes,
                    "market_odds": matched_odds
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
        max_results=7,
        days=2
    )
    
    block = f"==================================================\n"
    block += f"MECCS: [{match['league']}] {match['home']} vs {match['away']} (UTC: {match['time']})\n"
    block += f"==================================================\n\n"
    
    if match["market_odds"]:
        block += f"--- PIACI SZORZÓK & PINNACLE NO-VIG ---\n{match['market_odds']}\n\n"
        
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
