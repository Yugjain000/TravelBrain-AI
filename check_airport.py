import airportsdata

data = airportsdata.load("IATA")
print("NAG:", data.get("NAG"))

for code, r in data.items():
    if "nagpur" in (r["city"] + " " + r["name"]).lower():
        print("MATCH:", code, r["city"], "|", r["name"])

for code in ["DEL", "BOM", "BLR", "HYD", "CCU", "MAA", "PNQ", "CDG", "JFK"]:
    print(code, "->", data[code]["city"])