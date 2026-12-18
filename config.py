from dotenv import load_dotenv
import os
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID")
GMAIL_USER = os.getenv("GMAIL_USER")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD")
GMAIL_ACCOUNTS = []
for i in range(1, 21):
    user = os.getenv(f"GMAIL_USER_{i}")
    password = os.getenv(f"GMAIL_APP_PASSWORD_{i}")
    if user and password:
        GMAIL_ACCOUNTS.append({"user": user, "password": password})
if not GMAIL_ACCOUNTS and GMAIL_USER and GMAIL_APP_PASSWORD:
    GMAIL_ACCOUNTS.append({"user": GMAIL_USER, "password": GMAIL_APP_PASSWORD})
EMAILS_PER_ACCOUNT_PER_DAY = 90

CAMPAIGN = {
    "goal": "freelancing",
    "sender_name": "Anshul",
    "sender_website": "anshul.my",
    "sender_service": "AI Agent Systems — automated AI employees for your business",

    "target_niches": [
        # Highest priority niches (best fit for AI Agent Systems)
        "real estate agent", "real estate developer", "property dealer",
        "clinic", "dental clinic", "hospital",
        "law firm", "ca firm", "chartered accountant",
        "coaching institute", "tuition center",
        "marketing agency", "digital marketing agency",
        "hotel", "restaurant",
        "e-commerce company",
        "IT company", "software company", "startup",
        "manufacturing company",

        # High-value niches
        "web design agency", "advertising agency",
        "financial advisor", "investment firm",
        "insurance agency", "recruitment agency", "HR consultancy",
        "business consultant", "management consultant", "tax consultant",
        "immigration consultant", "visa consultant", "study abroad consultant",
        "music academy", "dance academy", "yoga studio",
        "fitness center", "gym",
        "physiotherapy clinic", "ayurveda clinic",
        "dermatology clinic", "eye clinic", "pediatric clinic",
        "orthopedic clinic", "diagnostic center", "pathology lab",
        "veterinary clinic", "pet shop",
        "automobile dealer", "car showroom", "bike showroom",
        "car service center", "driving school",
        "printing press", "packaging company", "textile company",
        "export company", "import company", "trading company",
        "wholesale dealer", "distributor",
        "construction company",
        "home decor store", "furniture store", "modular kitchen",
        "security agency", "facility management company",
        "courier company", "freight company",
        "photography studio", "video production company",
        "graphic design studio",
        "public relations agency", "content writing agency",
        "dropshipping business",
        "food delivery business", "catering company", "bakery",
        "travel agency", "salon", "school", "pharmacy",
        "interior designer", "architect", "event planner",
        "clothing store", "jewelry shop", "electronics store",
        "logistics company",
        "spa", "beauty parlour", "nail studio", "tattoo studio",
        "astrologer", "vastu consultant",
        "solar energy company", "renewable energy company",
        "electrical contractor", "plumbing company", "civil contractor",
    ],

    "target_locations": [
        # Delhi NCR
        "Dwarka Delhi", "New Delhi", "Gurugram", "Noida", "Faridabad",
        "Ghaziabad", "Greater Noida", "Rohini Delhi", "Pitampura Delhi",
        "Lajpat Nagar Delhi", "Saket Delhi", "Vasant Kunj Delhi",
        "Connaught Place Delhi", "Karol Bagh Delhi", "Rajouri Garden Delhi",

        # Mumbai
        "Andheri Mumbai", "Bandra Mumbai", "Borivali Mumbai",
        "Thane Mumbai", "Navi Mumbai", "Powai Mumbai", "Dadar Mumbai",
        "Malad Mumbai", "Goregaon Mumbai", "Kandivali Mumbai",
        "Worli Mumbai", "Lower Parel Mumbai", "Kurla Mumbai",

        # Bangalore
        "Bangalore", "Koramangala Bangalore", "Indiranagar Bangalore",
        "Whitefield Bangalore", "Electronic City Bangalore",
        "HSR Layout Bangalore", "Jayanagar Bangalore",

        # Pune
        "Pune", "Kothrud Pune", "Wakad Pune", "Hinjewadi Pune",
        "Baner Pune", "Viman Nagar Pune", "Kalyani Nagar Pune",

        # Hyderabad
        "Hyderabad", "Banjara Hills Hyderabad", "Jubilee Hills Hyderabad",
        "Hitec City Hyderabad", "Gachibowli Hyderabad", "Secunderabad",

        # Chennai
        "Chennai", "Anna Nagar Chennai", "T Nagar Chennai",
        "Velachery Chennai", "OMR Chennai", "Adyar Chennai",

        # Kolkata
        "Kolkata", "Salt Lake Kolkata", "New Town Kolkata",
        "Park Street Kolkata", "Rajarhat Kolkata",

        # Ahmedabad
        "Ahmedabad", "Satellite Ahmedabad", "Prahlad Nagar Ahmedabad",
        "SG Highway Ahmedabad", "Navrangpura Ahmedabad",

        # Other major Indian cities
        "Jaipur", "Surat", "Lucknow", "Chandigarh",
        "Indore", "Bhopal", "Nagpur", "Coimbatore",
        "Kochi", "Thiruvananthapuram", "Visakhapatnam",
        "Vadodara", "Rajkot", "Ludhiana", "Amritsar",
        "Agra", "Varanasi", "Patna", "Ranchi",
        "Bhubaneswar", "Guwahati", "Dehradun", "Jodhpur",
        "Udaipur", "Nashik", "Aurangabad", "Mysore",
        "Mangalore", "Hubli", "Belgaum", "Tiruchirappalli",
        "Madurai", "Salem", "Vijayawada", "Warangal",

        # UAE
        "Dubai UAE", "Abu Dhabi UAE", "Sharjah UAE",
        "Ajman UAE", "Dubai Marina UAE", "Downtown Dubai UAE",
        "Business Bay Dubai", "JLT Dubai", "Deira Dubai",

        # UK
        "London UK", "Manchester UK", "Birmingham UK",
        "Leeds UK", "Glasgow UK", "Liverpool UK",
        "Bristol UK", "Leicester UK", "Bradford UK",

        # USA
        "New York USA", "New Jersey USA", "Chicago USA",
        "Houston USA", "Dallas USA", "Los Angeles USA",
        "San Francisco USA", "Seattle USA", "Atlanta USA",
        "Boston USA", "Miami USA", "Washington DC USA",

        # Canada
        "Toronto Canada", "Vancouver Canada", "Calgary Canada",
        "Edmonton Canada", "Ottawa Canada", "Mississauga Canada",
        "Brampton Canada", "Surrey Canada",

        # Australia
        "Sydney Australia", "Melbourne Australia", "Brisbane Australia",
        "Perth Australia", "Adelaide Australia",

        # Other International
        "Singapore", "Kuala Lumpur Malaysia", "Doha Qatar",
        "Riyadh Saudi Arabia", "Jeddah Saudi Arabia",
        "Muscat Oman", "Bahrain", "Kuwait City Kuwait",
        "Nairobi Kenya", "Johannesburg South Africa",
        "Cape Town South Africa", "Lagos Nigeria",
        "Amsterdam Netherlands", "Frankfurt Germany",
        "Paris France", "Dublin Ireland", "Zurich Switzerland",
        "Stockholm Sweden", "Oslo Norway", "Copenhagen Denmark",
        "Auckland New Zealand", "Wellington New Zealand",
    ],

    "location_language_map": {
        "delhi": "Hindi/English mix (Hinglish), casual and local",
        "dwarka": "Hindi/English mix (Hinglish), casual and local",
        "gurugram": "Hindi/English mix (Hinglish), professional",
        "noida": "Hindi/English mix (Hinglish), professional",
        "ghaziabad": "Hindi/English mix (Hinglish), professional",
        "mumbai": "Hindi/English mix, Mumbai style casual",
        "pune": "Marathi/English mix, friendly tone",
        "bangalore": "English, tech-savvy professional tone",
        "bengaluru": "English, tech-savvy professional tone",
        "chennai": "Tamil/English mix, respectful formal tone",
        "hyderabad": "Telugu/English mix, friendly professional",
        "kolkata": "Bengali/English mix, warm and respectful",
        "ahmedabad": "Gujarati/English mix, business-friendly",
        "jaipur": "Hindi/English mix, warm and traditional",
        "lucknow": "Hindi/English mix, warm and polite",
        "indore": "Hindi/English mix, friendly professional",
        "chandigarh": "Hindi/English mix, professional",
        "kochi": "Malayalam/English mix, friendly professional",
        "default_india": "Hindi/English mix, friendly professional",
        "default_international": "English only, professional and concise"
    },

    "emails_per_day": 30,
    "followup_after_days": 3,
    "max_followups": 2
}