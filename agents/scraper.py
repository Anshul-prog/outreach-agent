import requests
from config import GOOGLE_MAPS_API_KEY, CAMPAIGN
from connectors.sheets import get_sheet
from rich.console import Console
from rich.progress import track
import time

console = Console()


def search_places(query, api_key):
    """
    Searches for places using the Places API (New) Text Search endpoint.
    Returns a list of place results.
    """
    url = "https://places.googleapis.com/v1/places:searchText"
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.nationalPhoneNumber,places.websiteUri,places.rating,places.userRatingCount,places.id"
    }
    payload = {"textQuery": query}
    response = requests.post(url, json=payload, headers=headers)
    return response.json().get("places", [])


def get_place_details(place_id, api_key):
    """
    Gets detailed info for a single place using the Places API (New).
    """
    url = f"https://places.googleapis.com/v1/places/{place_id}"
    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": "displayName,formattedAddress,nationalPhoneNumber,websiteUri,rating,userRatingCount"
    }
    response = requests.get(url, headers=headers)
    return response.json()


def scrape_businesses():
    """
    Scrapes businesses from Google Maps based on 
    campaign niches and locations.
    Saves results to Google Sheets.
    Uses the Places API (New) via direct HTTP requests.
    """
    sheet = get_sheet("Leads")
    
    headers = [
        "Business Name", "Niche", "Location", "Address", "Phone",
        "Website", "Email", "Rating", "Reviews", "Email Status",
        "Email Sent", "Email Sent Date", "Reply Received",
        "Follow Up 1 Sent", "Follow Up 2 Sent", "Status", "Notes"
    ]
    
    # Check if headers exist and are correct, if not clear and re-add
    existing = sheet.get_all_values()
    if not existing or len(existing[0]) < 2 or existing[0][0] != "Business Name":
        console.print("[yellow]Clearing sheet and adding proper headers...[/yellow]")
        sheet.clear()
        sheet.append_row(headers)
        existing = [headers]
    
    existing_names = [row[0] for row in existing[1:] if row[0]]
    
    total_found = 0
    
    for niche in CAMPAIGN["target_niches"]:
        for location in CAMPAIGN["target_locations"]:
            query = f"{niche} {location}"
            console.print(f"\n[cyan]Searching: {query}[/cyan]")
            
            try:
                # Search using Places API (New)
                places = search_places(query, GOOGLE_MAPS_API_KEY)
                
                for place in track(places, description=f"Processing {niche}..."):
                    # Extract display name
                    display_name = place.get("displayName", {})
                    name = display_name.get("text", "") if isinstance(display_name, dict) else str(display_name)
                    
                    # Skip duplicates
                    if name in existing_names:
                        continue
                    
                    # Get detailed place info
                    place_id = place.get("id", "")
                    if place_id:
                        details = get_place_details(place_id, GOOGLE_MAPS_API_KEY)
                    else:
                        details = place
                    
                    # Extract fields from new API response format
                    detail_name = details.get("displayName", {})
                    final_name = detail_name.get("text", name) if isinstance(detail_name, dict) else name
                    
                    row = [
                        final_name,
                        niche,
                        location,
                        details.get("formattedAddress", ""),
                        details.get("nationalPhoneNumber", ""),
                        details.get("websiteUri", ""),
                        "",  # Email (filled by extractor)
                        str(details.get("rating", "")),
                        str(details.get("userRatingCount", "")),
                        "Pending",  # Email Status
                        "No",       # Email Sent
                        "",         # Email Sent Date
                        "No",       # Reply Received
                        "No",       # Follow Up 1
                        "No",       # Follow Up 2
                        "New",      # Status
                        ""          # Notes
                    ]
                    
                    sheet.append_row(row)
                    existing_names.append(final_name)
                    total_found += 1
                    time.sleep(0.1)
                    
            except Exception as e:
                console.print(f"[red]Error: {e}[/red]")
                continue
    
    console.print(f"\n[green]✅ Found {total_found} new businesses![/green]")
    return total_found
