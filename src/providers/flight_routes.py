"""Domestic Indian flight connectivity & routing engine.

Provides direct flight route data and connecting ('via-hub') multi-leg
flight resolution across major Indian hubs (DEL, BOM, BLR, HYD, CCU, JAI)
and tourist gateways.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional


@dataclass
class FlightLegInfo:
    from_iata: str
    to_iata: str
    from_name: str
    to_name: str
    duration_minutes: int
    airlines: list[str]
    typical_fare: int

    @property
    def time_str(self) -> str:
        h, m = divmod(self.duration_minutes, 60)
        return f"{h}h {m:02d}m" if m else f"{h}h"


@dataclass
class FlightRouteOption:
    origin_iata: str
    dest_iata: str
    origin_city: str
    dest_city: str
    is_direct: bool
    via_hub: Optional[str] = None
    via_hub_name: Optional[str] = None
    legs: list[FlightLegInfo] = field(default_factory=list)
    layover_minutes: int = 0
    total_minutes: int = 0
    estimated_fare: int = 0

    @property
    def total_time_str(self) -> str:
        h, m = divmod(self.total_minutes, 60)
        return f"{h}h {m:02d}m" if m else f"{h}h"

    @property
    def route_summary(self) -> str:
        if self.is_direct:
            return f"{self.origin_iata} -> {self.dest_iata} (Direct)"
        return f"{self.origin_iata} -> {self.via_hub} -> {self.dest_iata} (via {self.via_hub_name or self.via_hub})"


# Key Hubs in India
AIRPORT_NAMES: dict[str, tuple[str, str]] = {
    # IATA: (City Name, Airport Name)
    "DEL": ("Delhi", "Indira Gandhi International Airport"),
    "BOM": ("Mumbai", "Chhatrapati Shivaji Maharaj International Airport"),
    "BLR": ("Bengaluru", "Kempegowda International Airport"),
    "HYD": ("Hyderabad", "Rajiv Gandhi International Airport"),
    "CCU": ("Kolkata", "Netaji Subhas Chandra Bose International Airport"),
    "MAA": ("Chennai", "Chennai International Airport"),
    "JAI": ("Jaipur", "Jaipur International Airport"),
    "NAG": ("Nagpur", "Dr. Babasaheb Ambedkar International Airport"),
    "PNQ": ("Pune", "Pune Airport"),
    "AMD": ("Ahmedabad", "Sardar Vallabhbhai Patel International Airport"),
    "LKO": ("Lucknow", "Chaudhary Charan Singh International Airport"),
    "UDR": ("Udaipur", "Maharana Pratap Airport"),
    "JDH": ("Jodhpur", "Jodhpur Airport"),
    "JSA": ("Jaisalmer", "Jaisalmer Airport"),
    "GOI": ("Goa", "Goa Dabolim Airport"),
    "GOX": ("Goa", "Manohar International Airport Mopa"),
    "COK": ("Kochi", "Cochin International Airport"),
    "SXR": ("Srinagar", "Sheikh ul-Alam International Airport"),
    "IXC": ("Chandigarh", "Shaheed Bhagat Singh International Airport"),
    "DED": ("Dehradun", "Jolly Grant Airport"),
    "KUU": ("Kullu", "Kullu-Manali Airport Bhuntar"),
    "IXB": ("Bagdogra", "Bagdogra Airport"),
    "VNS": ("Varanasi", "Lal Bahadur Shastri International Airport"),
    "IXL": ("Leh", "Kushok Bakula Rimpochee Airport"),
    "ATQ": ("Amritsar", "Sri Guru Ram Dass Jee International Airport"),
    "GAU": ("Guwahati", "Lokpriya Gopinath Bordoloi International Airport"),
    "CJB": ("Coimbatore", "Coimbatore International Airport"),
    "IXM": ("Madurai", "Madurai Airport"),
}

CITY_TO_AIRPORT: dict[str, str] = {
    "delhi": "DEL",
    "new delhi": "DEL",
    "mumbai": "BOM",
    "bombay": "BOM",
    "bengaluru": "BLR",
    "bangalore": "BLR",
    "hyderabad": "HYD",
    "kolkata": "CCU",
    "calcutta": "CCU",
    "chennai": "MAA",
    "madras": "MAA",
    "jaipur": "JAI",
    "nagpur": "NAG",
    "pune": "PNQ",
    "ahmedabad": "AMD",
    "lucknow": "LKO",
    "udaipur": "UDR",
    "jodhpur": "JDH",
    "jaisalmer": "JDH",  # Primary commercial gateway
    "goa": "GOI",
    "kochi": "COK",
    "cochin": "COK",
    "munnar": "COK",
    "alleppey": "COK",
    "srinagar": "SXR",
    "kashmir": "SXR",
    "gulmarg": "SXR",
    "shimla": "IXC",
    "chandigarh": "IXC",
    "dehradun": "DED",
    "rishikesh": "DED",
    "mussoorie": "DED",
    "manali": "KUU",
    "kullu": "KUU",
    "darjeeling": "IXB",
    "gangtok": "IXB",
    "bagdogra": "IXB",
    "varanasi": "VNS",
    "kashi": "VNS",
    "banaras": "VNS",
    "leh": "IXL",
    "ladakh": "IXL",
    "amritsar": "ATQ",
    "ooty": "CJB",
    "hampi": "BLR",
}

# Curated direct routes: (from_iata, to_iata) -> (duration_min, airlines, typical_fare_inr)
DIRECT_ROUTES: dict[tuple[str, str], tuple[int, list[str], int]] = {
    # Delhi hub
    ("DEL", "BOM"): (130, ["IndiGo", "Air India", "Vistara", "Akasa"], 4500),
    ("DEL", "BLR"): (165, ["IndiGo", "Air India", "Akasa"], 5200),
    ("DEL", "HYD"): (135, ["IndiGo", "Air India"], 4400),
    ("DEL", "CCU"): (130, ["IndiGo", "Air India", "SpiceJet"], 4800),
    ("DEL", "MAA"): (175, ["IndiGo", "Air India"], 5500),
    ("DEL", "PNQ"): (125, ["IndiGo", "Air India", "SpiceJet"], 4200),
    ("DEL", "AMD"): (90, ["IndiGo", "Air India", "SpiceJet"], 3600),
    ("DEL", "NAG"): (100, ["IndiGo", "Air India"], 4200),
    ("DEL", "UDR"): (80, ["IndiGo", "Air India", "SpiceJet"], 3900),
    ("DEL", "JDH"): (75, ["IndiGo", "Air India"], 3800),
    ("DEL", "JSA"): (90, ["SpiceJet", "IndiGo"], 4800),
    ("DEL", "GOI"): (150, ["IndiGo", "Air India", "Akasa"], 5200),
    ("DEL", "GOX"): (150, ["IndiGo", "Akasa"], 5000),
    ("DEL", "SXR"): (90, ["IndiGo", "Air India", "SpiceJet"], 5600),
    ("DEL", "IXC"): (60, ["IndiGo", "Air India"], 2900),
    ("DEL", "DED"): (55, ["IndiGo", "Air India"], 2800),
    ("DEL", "KUU"): (80, ["Alliance Air"], 6800),
    ("DEL", "IXB"): (120, ["IndiGo", "Air India", "SpiceJet"], 4900),
    ("DEL", "VNS"): (80, ["IndiGo", "Air India", "SpiceJet"], 3800),
    ("DEL", "IXL"): (85, ["IndiGo", "Air India", "SpiceJet"], 6200),
    ("DEL", "COK"): (190, ["IndiGo", "Air India"], 6200),
    ("DEL", "ATQ"): (65, ["IndiGo", "Air India"], 3100),
    ("DEL", "JAI"): (55, ["IndiGo", "Alliance Air"], 2600),
    ("DEL", "LKO"): (65, ["IndiGo", "Air India"], 3100),

    # Mumbai hub
    ("BOM", "DEL"): (130, ["IndiGo", "Air India", "Vistara", "Akasa"], 4500),
    ("BOM", "BLR"): (100, ["IndiGo", "Air India", "Akasa"], 3800),
    ("BOM", "HYD"): (85, ["IndiGo", "Air India"], 3500),
    ("BOM", "CCU"): (155, ["IndiGo", "Air India"], 5200),
    ("BOM", "MAA"): (115, ["IndiGo", "Air India"], 4100),
    ("BOM", "NAG"): (90, ["IndiGo", "Air India"], 3600),
    ("BOM", "GOI"): (70, ["IndiGo", "Air India"], 3200),
    ("BOM", "GOX"): (70, ["IndiGo", "Akasa"], 3200),
    ("BOM", "UDR"): (85, ["IndiGo", "Air India"], 4200),
    ("BOM", "JDH"): (95, ["IndiGo", "Air India"], 4400),
    ("BOM", "JSA"): (105, ["SpiceJet", "IndiGo"], 5200),
    ("BOM", "JAI"): (110, ["IndiGo", "Air India"], 4100),
    ("BOM", "COK"): (115, ["IndiGo", "Air India"], 3900),
    ("BOM", "VNS"): (130, ["IndiGo", "Air India"], 5100),
    ("BOM", "SXR"): (170, ["IndiGo", "Air India"], 7200),
    ("BOM", "IXC"): (135, ["IndiGo", "Air India"], 5400),
    ("BOM", "DED"): (130, ["IndiGo"], 5200),
    ("BOM", "AMD"): (70, ["IndiGo", "Air India"], 3000),

    # Reverse pairs of Delhi
    ("BLR", "DEL"): (165, ["IndiGo", "Air India"], 5200),
    ("HYD", "DEL"): (135, ["IndiGo", "Air India"], 4400),
    ("CCU", "DEL"): (130, ["IndiGo", "Air India"], 4800),
    ("MAA", "DEL"): (175, ["IndiGo", "Air India"], 5500),
    ("PNQ", "DEL"): (125, ["IndiGo", "Air India"], 4200),
    ("AMD", "DEL"): (90, ["IndiGo", "Air India"], 3600),
    ("NAG", "DEL"): (100, ["IndiGo", "Air India"], 4200),
    ("UDR", "DEL"): (80, ["IndiGo", "Air India"], 3900),
    ("JDH", "DEL"): (75, ["IndiGo", "Air India"], 3800),
    ("JSA", "DEL"): (90, ["SpiceJet", "IndiGo"], 4800),
    ("GOI", "DEL"): (150, ["IndiGo", "Air India"], 5200),
    ("SXR", "DEL"): (90, ["IndiGo", "Air India"], 5600),
    ("IXC", "DEL"): (60, ["IndiGo", "Air India"], 2900),
    ("DED", "DEL"): (55, ["IndiGo", "Air India"], 2800),
    ("KUU", "DEL"): (80, ["Alliance Air"], 6800),
    ("IXB", "DEL"): (120, ["IndiGo", "Air India"], 4900),
    ("VNS", "DEL"): (80, ["IndiGo", "Air India"], 3800),
    ("IXL", "DEL"): (85, ["IndiGo", "Air India"], 6200),
    ("COK", "DEL"): (190, ["IndiGo", "Air India"], 6200),
    ("JAI", "DEL"): (55, ["IndiGo", "Alliance Air"], 2600),
    ("LKO", "DEL"): (65, ["IndiGo", "Air India"], 3100),

    # Reverse pairs of Mumbai
    ("BLR", "BOM"): (100, ["IndiGo", "Air India"], 3800),
    ("HYD", "BOM"): (85, ["IndiGo", "Air India"], 3500),
    ("CCU", "BOM"): (155, ["IndiGo", "Air India"], 5200),
    ("MAA", "BOM"): (115, ["IndiGo", "Air India"], 4100),
    ("NAG", "BOM"): (90, ["IndiGo", "Air India"], 3600),
    ("GOI", "BOM"): (70, ["IndiGo", "Air India"], 3200),
    ("UDR", "BOM"): (85, ["IndiGo", "Air India"], 4200),
    ("JDH", "BOM"): (95, ["IndiGo", "Air India"], 4400),
    ("JSA", "BOM"): (105, ["SpiceJet", "IndiGo"], 5200),
    ("JAI", "BOM"): (110, ["IndiGo", "Air India"], 4100),
    ("COK", "BOM"): (115, ["IndiGo", "Air India"], 3900),
    ("VNS", "BOM"): (130, ["IndiGo", "Air India"], 5100),
    ("SXR", "BOM"): (170, ["IndiGo", "Air India"], 7200),
    ("IXC", "BOM"): (135, ["IndiGo", "Air India"], 5400),
    ("DED", "BOM"): (130, ["IndiGo"], 5200),
    ("AMD", "BOM"): (70, ["IndiGo", "Air India"], 3000),

    # Other inter-city direct links
    ("BLR", "GOI"): (75, ["IndiGo", "Air India", "Akasa"], 3200),
    ("GOI", "BLR"): (75, ["IndiGo", "Air India", "Akasa"], 3200),
    ("HYD", "GOI"): (80, ["IndiGo", "Air India"], 3500),
    ("GOI", "HYD"): (80, ["IndiGo", "Air India"], 3500),
    ("BLR", "COK"): (65, ["IndiGo", "Air India"], 2900),
    ("COK", "BLR"): (65, ["IndiGo", "Air India"], 2900),
    ("CCU", "IXB"): (60, ["IndiGo", "Air India", "SpiceJet"], 2800),
    ("IXB", "CCU"): (60, ["IndiGo", "Air India", "SpiceJet"], 2800),
    ("BLR", "HYD"): (70, ["IndiGo", "Air India"], 3100),
    ("HYD", "BLR"): (70, ["IndiGo", "Air India"], 3100),
    ("AMD", "JDH"): (65, ["IndiGo"], 3200),
    ("JDH", "AMD"): (65, ["IndiGo"], 3200),
    ("JAI", "UDR"): (55, ["IndiGo"], 2600),
    ("UDR", "JAI"): (55, ["IndiGo"], 2600),
    ("JAI", "JDH"): (60, ["IndiGo"], 2800),
    ("JDH", "JAI"): (60, ["IndiGo"], 2800),
    ("NAG", "BLR"): (105, ["IndiGo"], 4000),
    ("BLR", "NAG"): (105, ["IndiGo"], 4000),
    ("NAG", "HYD"): (70, ["IndiGo"], 3200),
    ("HYD", "NAG"): (70, ["IndiGo"], 3200),
    ("NAG", "PNQ"): (75, ["IndiGo"], 3400),
    ("PNQ", "NAG"): (75, ["IndiGo"], 3400),
}

# Major connecting hubs to check when no direct flight exists
CONNECTING_HUBS = ["DEL", "BOM", "BLR", "JAI"]


def _airport_name(code: str) -> str:
    if code in AIRPORT_NAMES:
        return AIRPORT_NAMES[code][1]
    return f"{code} Airport"


def _city_name(code: str) -> str:
    if code in AIRPORT_NAMES:
        return AIRPORT_NAMES[code][0]
    return code


def resolve_iata(query: str) -> Optional[str]:
    """Resolve an IATA code or city name to a standard 3-letter IATA code."""
    if not query:
        return None
    code = query.strip().upper()
    if code in AIRPORT_NAMES:
        return code
    q_norm = query.strip().lower()
    return CITY_TO_AIRPORT.get(q_norm)


def find_flight_routes(origin_query: str, dest_query: str) -> list[FlightRouteOption]:
    """Find direct or connecting flight options between two airports/cities.
    
    If direct flight exists: returns direct option.
    If no direct flight exists: automatically checks connecting routes via major hubs
    (DEL, BOM, BLR, JAI) with realistic layover times and through-fares.
    """
    origin_iata = resolve_iata(origin_query)
    dest_iata = resolve_iata(dest_query)

    if not origin_iata or not dest_iata or origin_iata == dest_iata:
        return []

    origin_city = _city_name(origin_iata)
    dest_city = _city_name(dest_iata)

    options: list[FlightRouteOption] = []

    # 1. Direct Route Check
    direct_key = (origin_iata, dest_iata)
    if direct_key in DIRECT_ROUTES:
        dur, airlines, fare = DIRECT_ROUTES[direct_key]
        leg = FlightLegInfo(
            from_iata=origin_iata,
            to_iata=dest_iata,
            from_name=_airport_name(origin_iata),
            to_name=_airport_name(dest_iata),
            duration_minutes=dur,
            airlines=airlines,
            typical_fare=fare,
        )
        options.append(
            FlightRouteOption(
                origin_iata=origin_iata,
                dest_iata=dest_iata,
                origin_city=origin_city,
                dest_city=dest_city,
                is_direct=True,
                legs=[leg],
                layover_minutes=0,
                total_minutes=dur,
                estimated_fare=fare,
            )
        )
        return options

    # 2. Connecting Hub Routes Check (Via Flights)
    for hub in CONNECTING_HUBS:
        if hub == origin_iata or hub == dest_iata:
            continue

        leg1_key = (origin_iata, hub)
        leg2_key = (hub, dest_iata)

        if leg1_key in DIRECT_ROUTES and leg2_key in DIRECT_ROUTES:
            dur1, airlines1, fare1 = DIRECT_ROUTES[leg1_key]
            dur2, airlines2, fare2 = DIRECT_ROUTES[leg2_key]

            # Realistic domestic connection layover (90 to 110 minutes)
            layover = 100
            total_time = dur1 + layover + dur2
            # Through-fare discount on connecting bookings (~10% off sum of legs)
            combined_fare = int(round((fare1 + fare2) * 0.90 / 100.0) * 100)

            hub_city, hub_airport = AIRPORT_NAMES.get(hub, (hub, f"{hub} Airport"))

            leg1 = FlightLegInfo(
                from_iata=origin_iata,
                to_iata=hub,
                from_name=_airport_name(origin_iata),
                to_name=hub_airport,
                duration_minutes=dur1,
                airlines=airlines1,
                typical_fare=fare1,
            )
            leg2 = FlightLegInfo(
                from_iata=hub,
                to_iata=dest_iata,
                from_name=hub_airport,
                to_name=_airport_name(dest_iata),
                duration_minutes=dur2,
                airlines=airlines2,
                typical_fare=fare2,
            )

            options.append(
                FlightRouteOption(
                    origin_iata=origin_iata,
                    dest_iata=dest_iata,
                    origin_city=origin_city,
                    dest_city=dest_city,
                    is_direct=False,
                    via_hub=hub,
                    via_hub_name=hub_city,
                    legs=[leg1, leg2],
                    layover_minutes=layover,
                    total_minutes=total_time,
                    estimated_fare=combined_fare,
                )
            )

    # Sort connecting options by total transit time
    options.sort(key=lambda o: o.total_minutes)
    return options[:2]  # Return top 2 optimal connecting routes
