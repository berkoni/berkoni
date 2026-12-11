import os

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from database import SessionLocal, get_db, engine
import models
import random
import requests

models.Base.metadata.create_all(bind=engine)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

GOOGLE_MAPS_API_KEY = os.environ["GOOGLE_MAPS_API_KEY"]

# 1. ÜNLÜ YERLER MODU VERİ HAVUZU (Famous Places Pool)
FAMOUS_PLACES = [
    {"name": "Eiffel Tower, France", "lat": 48.8584, "lng": 2.2945},
    {"name": "Colosseum, Italy", "lat": 41.8902, "lng": 12.4922},
    {"name": "Statue of Liberty, USA", "lat": 40.6892, "lng": -74.0445},
    {"name": "Taj Mahal, India", "lat": 27.1751, "lng": 78.0421},
    {"name": "Pyramids of Giza, Egypt", "lat": 29.9792, "lng": 31.1342},
    {"name": "Machu Picchu, Peru", "lat": -13.1631, "lng": -72.5450},
    {"name": "Christ the Redeemer, Brazil", "lat": -22.9519, "lng": -43.2105},
    {"name": "Petra, Jordan", "lat": 30.3285, "lng": 35.4444},
    {"name": "Sydney Opera House, Australia", "lat": -33.8568, "lng": 151.2153},
    {"name": "Stonehenge, UK", "lat": 51.1789, "lng": -1.8262}
]

# 2. SAÇMA KAMERALAR MODU VERİ HAVUZU (Gen 1 / Blurry / Low Cam Pool)
BLURRY_LOCATIONS = [
    {"desc": "Blurry US Gen 1 Road", "lat": 35.4671, "lng": -112.1245},
    {"desc": "Low-Cam Japan Narrow Valley", "lat": 36.2341, "lng": 137.9812},
    {"desc": "Insect on Lens Australia Outpost", "lat": -24.5121, "lng": 133.4510},
    {"desc": "Extreme Sun Glare South Africa", "lat": -31.2541, "lng": 24.1523},
    {"desc": "Old Camera Canadian Dirt Track", "lat": 53.1214, "lng": -114.5124},
    {"desc": "Blurry Rural New Zealand Road", "lat": -41.1245, "lng": 172.5124},
    {"desc": "Dusty Lens Nevada Desert", "lat": 38.1524, "lng": -117.8451}
]

# 3. SPESİFİK ÜLKELERİN COĞRAFİ SINIR BLOKLARI (Bounding Boxes)
COUNTRY_BOUNDS = {
    "us": {"lat_min": 25.0, "lat_max": 49.0, "lng_min": -125.0, "lng_max": -70.0},
    "jp": {"lat_min": 31.0, "lat_max": 45.0, "lng_min": 130.0, "lng_max": 142.0},
    "de": {"lat_min": 47.4, "lat_max": 55.0, "lng_min": 6.0, "lng_max": 15.0},
    "fr": {"lat_min": 42.5, "lat_max": 51.0, "lng_min": -5.0, "lng_max": 8.0},
    "br": {"lat_min": -30.0, "lat_max": 5.0, "lng_min": -70.0, "lng_max": -35.0},
    "au": {"lat_min": -39.0, "lat_max": -10.0, "lng_min": 113.0, "lng_max": 153.0},
    "ca": {"lat_min": 45.0, "lat_max": 65.0, "lng_min": -130.0, "lng_max": -60.0}
}

def determine_rank_title(lp: int) -> str:
    if lp < 1000:
        return "Bronz Gezgin"
    elif lp < 3000:
        return "Gümüş Kaşif"
    elif lp < 6000:
        return "Altın Seyyah"
    else:
        return "Atlas Lideri"

@app.post("/api/register")
def register_user(user_data: dict, db: Session = Depends(get_db)):
    username = str(user_data.get("username", "")).strip().lower()
    password = str(user_data.get("password", "")).strip()

    if not username or not password:
        raise HTTPException(status_code=400, detail="Kullanıcı adı ve şifre alanları boş bırakılamaz.")

    existing = db.query(models.UserProfile).filter(models.UserProfile.username == username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Bu gezgin adı sistemde zaten kayıtlı.")

    profile = models.UserProfile(
        username=username, 
        lp_points=0, 
        total_matches=0, 
        ranked_matches=0, 
        highest_score=0
    )
    
    if hasattr(profile, 'password'):
        setattr(profile, 'password', password)
        
    db.add(profile)
    db.commit()
    return {"status": "success", "message": "Gezgin kaydı başarıyla oluşturuldu."}

@app.post("/api/login")
def login_user(user_data: dict, db: Session = Depends(get_db)):
    username = str(user_data.get("username", "")).strip().lower()
    password = str(user_data.get("password", "")).strip()

    profile = db.query(models.UserProfile).filter(models.UserProfile.username == username).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Böyle bir gezgin kaydı bulunamadı.")
        
    if hasattr(profile, 'password') and getattr(profile, 'password') != password:
         raise HTTPException(status_code=400, detail="Girdiğiniz şifre hatalı.")

    return {"status": "success", "username": username}

# GELİŞMİŞ RADOM-LOCATION MOTORU (TÜM MODLARI DESTEKLER)
@app.get("/api/random-location")
def get_random_location(game_mode: str = "world", target_country: str = ""):
    # 1. Ünlü Yerler Modu
    if game_mode == "famous_places":
        loc = random.choice(FAMOUS_PLACES)
        return {"latitude": loc["lat"], "longitude": loc["lng"], "name": loc["name"]}

    # 2. Saçma Kameralar Modu
    if game_mode == "blurry_cameras":
        loc = random.choice(BLURRY_LOCATIONS)
        return {"latitude": loc["lat"], "longitude": loc["lng"], "desc": loc["desc"]}

    # Dinamik koordinat tarama döngüsü
    while True:
        # 3. Spesifik Ülke Modu Aktifse
        if game_mode == "single_country" and target_country in COUNTRY_BOUNDS:
            bounds = COUNTRY_BOUNDS[target_country]
            lat = random.uniform(bounds["lat_min"], bounds["lat_max"])
            lng = random.uniform(bounds["lng_min"], bounds["lng_max"])
            radius_search = 50000
        # 4. Standart / Diğer Modlar (Dünya Geneli)
        else:
            lat = random.uniform(-60, 75)
            lng = random.uniform(-180, 180)
            radius_search = 100000

        url = f"https://maps.googleapis.com/maps/api/streetview/metadata?location={lat},{lng}&radius={radius_search}&source=outdoor&key={GOOGLE_MAPS_API_KEY}"
        try:
            response = requests.get(url).json()
            if response.get("status") == "OK":
                actual_loc = response.get("location")
                return {"latitude": actual_loc["lat"], "longitude": actual_loc["lng"]}
        except Exception:
            pass

@app.post("/api/save-score")
def save_score(score_data: dict, db: Session = Depends(get_db)):
    username = str(score_data.get("username", "anonim")).strip().lower()
    final_score = int(score_data.get("score", 0))
    mode = str(score_data.get("game_mode", "unranked")).strip().lower()
    sub_mode = str(score_data.get("sub_mode", "standard")).strip().lower() # Yeni mod kırılımları için
    distance_val = float(score_data.get("distance", 0.0))
    max_rounds = int(score_data.get("max_rounds", 5))

    new_score = models.Score(username=username, score=final_score, distance=distance_val, game_mode=mode)
    db.add(new_score)

    profile = db.query(models.UserProfile).filter(models.UserProfile.username == username).first()
    if not profile:
        profile = models.UserProfile(username=username, lp_points=0, total_matches=0, ranked_matches=0, highest_score=0)
        db.add(profile)
        db.flush()

    profile.total_matches += 1
    if final_score > profile.highest_score:
        profile.highest_score = final_score

    lp_change = 0
    if mode == "ranked":
        profile.ranked_matches += 1
        base_target = max_rounds * 2000
        
        # Hardcore (Sansürlü) modda ekstra ödüllendirme kat sayısı
        multiplier = 1.3 if sub_mode == "censored_text" else 1.0
        
        lp_change = int(((final_score - base_target) / (max_rounds * 25)) * multiplier)
        
        if lp_change < -45: lp_change = -45
        if lp_change > 150: lp_change = 150  # Hardcore bonusu için üst sınırı artırdım
        if final_score > (max_rounds * 1500) and lp_change <= 0:
            lp_change = random.randint(10, 25)

        profile.lp_points += lp_change
        if profile.lp_points < 0: profile.lp_points = 0

    db.commit()
    return {
        "status": "success", 
        "current_lp": profile.lp_points, 
        "lp_change": lp_change,
        "rank_title": determine_rank_title(profile.lp_points)
    }

@app.get("/api/user-profile/{username}")
def get_user_profile(username: str, db: Session = Depends(get_db)):
    username_clean = str(username).strip().lower()
    profile = db.query(models.UserProfile).filter(models.UserProfile.username == username_clean).first()
    
    if not profile:
        return {
            "username": username_clean, "lp_points": 0, "total_matches": 0,
            "ranked_matches": 0, "highest_score": 0, "rank_title": "Bronz Gezgin"
        }
    
    return {
        "username": profile.username,
        "lp_points": profile.lp_points,
        "total_matches": profile.total_matches,
        "ranked_matches": profile.ranked_matches,
        "highest_score": profile.highest_score,
        "rank_title": determine_rank_title(profile.lp_points)
    }
