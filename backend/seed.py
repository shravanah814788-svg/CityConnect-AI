from __future__ import annotations

from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.database import SessionLocal, init_db
from backend.models import (
    Ambulance,
    Bus,
    BusRoute,
    BusStop,
    CityPlace,
    Driver,
    GovernmentService,
    TrustedContact,
    User,
    UserPreference,
)


def seed_reference_data(db: Session, include_demo_accounts: bool = False) -> None:
    """Populate real reference bus routes, verified government portals, and city places idempotently."""
    # 1. Government Services (official portals, never claiming direct submission)
    if db.query(GovernmentService).count() == 0:
        services = [
            GovernmentService(
                slug="birth-certificate",
                title="Birth Certificate Information",
                title_kn="ಜನನ ಪ್ರಮಾಣಪತ್ರ ಮಾಹಿತಿ",
                category="Civil Registration",
                summary="Official registration and certificate download guidance via e-JanMa / CRS India.",
                required_documents="Hospital discharge/birth summary, Parents' Aadhaar & ID proof, Address proof",
                official_portal_url="https://ejanma.karnataka.gov.in/",
                helpline="1800-425-9339",
                is_verified=True,
            ),
            GovernmentService(
                slug="death-certificate",
                title="Death Certificate Information",
                title_kn="ಮರಣ ಪ್ರಮಾಣಪತ್ರ ಮಾಹಿತಿ",
                category="Civil Registration",
                summary="Guidance for death registration and certified copy issuance through state CRS portal.",
                required_documents="Medical cause of death certificate, Deceased ID proof, Applicant ID proof",
                official_portal_url="https://ejanma.karnataka.gov.in/",
                helpline="1800-425-9339",
                is_verified=True,
            ),
            GovernmentService(
                slug="income-certificate",
                title="Income Certificate (Nadakacheri)",
                title_kn="ಆದಾಯ ಪ್ರಮಾಣಪತ್ರ",
                category="Revenue Services",
                summary="Apply or verify status through Karnataka Atalji Janasnehi Kendra (Nadakacheri) official portal.",
                required_documents="Aadhaar card, Ration card, Salary slip / Self-declaration, Address proof",
                official_portal_url="https://nadakacheri.karnataka.gov.in/",
                helpline="080-22224322",
                is_verified=True,
            ),
            GovernmentService(
                slug="caste-certificate",
                title="Caste Certificate (Nadakacheri)",
                title_kn="ಜಾತಿ ಪ್ರಮಾಣಪತ್ರ",
                category="Revenue Services",
                summary="Official application and verification details via Karnataka Revenue Department portal.",
                required_documents="Aadhaar card, School transfer certificate / Parent certificate, Address proof",
                official_portal_url="https://nadakacheri.karnataka.gov.in/",
                helpline="080-22224322",
                is_verified=True,
            ),
            GovernmentService(
                slug="property-tax",
                title="Property Tax Payment (BBMP / Municipal)",
                title_kn="ಆಸ್ತಿ ತೆರಿಗೆ ಪಾವತಿ",
                category="Municipal Services",
                summary="Official municipal property tax assessment, challan, and online receipt verification.",
                required_documents="SAS Application Number / PID Number, Previous Tax Receipt",
                official_portal_url="https://bbmptax.karnataka.gov.in/",
                helpline="1533",
                is_verified=True,
            ),
            GovernmentService(
                slug="water-supply",
                title="Water Supply & Sewerage (BWSSB)",
                title_kn="ನೀರು ಸರಬರಾಜು ಸೇವೆಗಳು",
                category="Utilities",
                summary="Official water connection status, billing, and grievance portal for Bengaluru Water Supply.",
                required_documents="RR Number, Khata / Ownership proof, ID proof",
                official_portal_url="https://bwssb.karnataka.gov.in/",
                helpline="1916",
                is_verified=True,
            ),
            GovernmentService(
                slug="electricity-services",
                title="Electricity Services (BESCOM)",
                title_kn="ವಿದ್ಯುತ್ ಸೇವೆಗಳು",
                category="Utilities",
                summary="Official electricity bill payment, outage reporting, and new meter services.",
                required_documents="Account ID / RR Number, Ownership or Rental agreement",
                official_portal_url="https://bescom.karnataka.gov.in/",
                helpline="1912",
                is_verified=True,
            ),
            GovernmentService(
                slug="ration-card",
                title="Ration Card Services (Ahara)",
                title_kn="ಪಡಿತರ ಚೀಟಿ ಸೇವೆಗಳು",
                category="Food & Civil Supplies",
                summary="Official ration card status, e-KYC, and member update portal.",
                required_documents="Aadhaar cards of family members, Income certificate, Residence proof",
                official_portal_url="https://ahara.karnataka.gov.in/",
                helpline="1967",
                is_verified=True,
            ),
            GovernmentService(
                slug="aadhaar-services",
                title="Aadhaar Official Portal (UIDAI)",
                title_kn="ಆಧಾರ್ ಅಧಿಕೃತ ಸೇವೆಗಳು",
                category="Identity Services",
                summary="Official UIDAI portal for Aadhaar appointment booking, address update, and PVC card status.",
                required_documents="Valid POI/POA documents per UIDAI list",
                official_portal_url="https://myaadhaar.uidai.gov.in/",
                helpline="1947",
                is_verified=True,
            ),
        ]
        db.add_all(services)

    # 2. City Places (12 categories, real Bengaluru landmarks/hospitals/stations)
    if db.query(CityPlace).count() == 0:
        places = [
            CityPlace(
                name="Victoria Hospital (BMCRI)",
                name_kn="ವಿಕ್ಟೋರಿಯಾ ಆಸ್ಪತ್ರೆ",
                category="Hospitals",
                address="Fort, Krishna Rajendra Rd, Bengaluru, Karnataka 560002",
                phone="080-26701150",
                latitude=12.9634,
                longitude=77.5736,
                is_verified=True,
                description="Major government tertiary care and trauma hospital.",
            ),
            CityPlace(
                name="St. Martha's Hospital",
                name_kn="ಸೇಂಟ್ ಮಾರ್ಥಾಸ್ ಆಸ್ಪತ್ರೆ",
                category="Hospitals",
                address="Nrupathunga Rd, Sampangi Rama Nagar, Bengaluru 560001",
                phone="080-22275081",
                latitude=12.9718,
                longitude=77.5861,
                is_verified=True,
                description="Multi-specialty hospital with 24/7 emergency unit.",
            ),
            CityPlace(
                name="Kempegowda Bus Station (Majestic)",
                name_kn="ಕೆಂಪೇಗೌಡ ಬಸ್ ನಿಲ್ದಾಣ (ಮೆಜೆಸ್ಟಿಕ್)",
                category="Bus Stations",
                address="Subhash Nagar, Majestic, Bengaluru 560009",
                phone=None,
                latitude=12.9778,
                longitude=77.5713,
                is_verified=True,
                description="Central BMTC and KSRTC intercity/intracity bus terminal.",
            ),
            CityPlace(
                name="Krantivira Sangolli Rayanna (KSR) Bengaluru Railway Station",
                name_kn="ಕೆಎಸ್ಆರ್ ಬೆಂಗಳೂರು ರೈಲು ನಿಲ್ದಾಣ",
                category="Railway Stations",
                address="M.G. Railway Colony, Majestic, Bengaluru 560023",
                phone="139",
                latitude=12.9784,
                longitude=77.5695,
                is_verified=True,
                description="Primary railway hub of Bengaluru.",
            ),
            CityPlace(
                name="Vidhana Soudha",
                name_kn="ವಿಧಾನ ಸೌಧ",
                category="Government Offices",
                address="Dr Ambedkar Veedhi, Sampangi Rama Nagar, Bengaluru 560001",
                phone=None,
                latitude=12.9797,
                longitude=77.5909,
                is_verified=True,
                description="Seat of the Karnataka State Legislature.",
            ),
            CityPlace(
                name="Cubbon Park Police Station",
                name_kn="ಕಬ್ಬನ್ ಪಾರ್ಕ್ ಪೊಲೀಸ್ ಠಾಣೆ",
                category="Police Stations",
                address="Kasturba Rd, Shanthala Nagar, Bengaluru 560001",
                phone="112",
                latitude=12.9749,
                longitude=77.5994,
                is_verified=True,
                description="City center police station.",
            ),
            CityPlace(
                name="Karnataka Fire & Emergency Services HQ",
                name_kn="ಅಗ್ನಿಶಾಮಕ ಮತ್ತು ತುರ್ತು ಸೇವೆಗಳ ಕೇಂದ್ರ ಕಚೇರಿ",
                category="Fire Stations",
                address="1 Annaswamy Mudaliar Rd, Ulsoor, Bengaluru 560042",
                phone="101",
                latitude=12.9791,
                longitude=77.6149,
                is_verified=True,
                description="State Fire and Emergency Services headquarters.",
            ),
            CityPlace(
                name="Indian Institute of Science (IISc)",
                name_kn="ಭಾರತೀಯ ವಿಜ್ಞಾನ ಸಂಸ್ಥೆ",
                category="Schools and Colleges",
                address="CV Raman Rd, Malleshwaram, Bengaluru 560012",
                phone=None,
                latitude=13.0219,
                longitude=77.5671,
                is_verified=True,
                description="Premier public research university.",
            ),
            CityPlace(
                name="Lalbagh Botanical Garden",
                name_kn="ಲಾಲ್‌ಬಾಗ್ ಸಸ್ಯೋದ್ಯಾನ",
                category="Tourist Places",
                address="Mavalli, Bengaluru 560004",
                phone=None,
                latitude=12.9507,
                longitude=77.5848,
                is_verified=True,
                description="Historic botanical garden and Glass House.",
            ),
            CityPlace(
                name="State Bank of India Local Head Office",
                name_kn="ಭಾರತೀಯ ಸ್ಟೇಟ್ ಬ್ಯಾಂಕ್",
                category="ATMs and Banks",
                address="65 St Mark's Rd, Shanthala Nagar, Bengaluru 560001",
                phone=None,
                latitude=12.9712,
                longitude=77.6009,
                is_verified=True,
                description="Main SBI branch and ATM complex.",
            ),
            CityPlace(
                name="Bangalore One Center - Malleshwaram",
                name_kn="ಬೆಂಗಳೂರು ಒನ್ ಕೇಂದ್ರ - ಮಲ್ಲೇಶ್ವರಂ",
                category="Public Services",
                address="Sampige Rd, Malleshwaram, Bengaluru 560003",
                phone=None,
                latitude=13.0031,
                longitude=77.5711,
                is_verified=True,
                description="Citizen utility and civic bill payment center.",
            ),
            CityPlace(
                name="MTR (Mavalli Tiffin Rooms)",
                name_kn="ಎಂಟಿಆರ್ ಲಾಲ್‌ಬಾಗ್ ರಸ್ತೆ",
                category="Restaurants",
                address="14 Lalbagh Rd, Mavalli, Bengaluru 560027",
                phone=None,
                latitude=12.9552,
                longitude=77.5855,
                is_verified=True,
                description="Historic South Indian restaurant near Lalbagh.",
            ),
            CityPlace(
                name="The Taj West End",
                name_kn="ತಾಜ್ ವೆಸ್ಟ್ ಎಂಡ್",
                category="Hotels",
                address="25 Race Course Rd, High Grounds, Bengaluru 560001",
                phone=None,
                latitude=12.9844,
                longitude=77.5849,
                is_verified=True,
                description="Heritage hotel near Race Course Road.",
            ),
        ]
        db.add_all(places)

    # 3. Bus Routes & Stops (real route geometry/stops, NO fake live bus positions)
    if db.query(BusRoute).count() == 0:
        r1 = BusRoute(
            route_code="335-E",
            name="Majestic ↔ ITPL Whitefield Express",
            name_kn="ಮೆಜೆಸ್ಟಿಕ್ ↔ ವೈಟ್‌ಫೀಲ್ಡ್ ಎಕ್ಸ್‌ಪ್ರೆಸ್",
            origin="Kempegowda Bus Station (Majestic)",
            destination="ITPL Whitefield",
            direction="Eastbound",
            estimated_duration_min=55,
            is_active=True,
        )
        r2 = BusRoute(
            route_code="KIA-9",
            name="Majestic ↔ Kempegowda Airport",
            name_kn="ಮೆಜೆಸ್ಟಿಕ್ ↔ ಕೆಂಪೇಗೌಡ ವಿಮಾನ ನಿಲ್ದಾಣ",
            origin="Kempegowda Bus Station (Majestic)",
            destination="Kempegowda International Airport",
            direction="Northbound",
            estimated_duration_min=65,
            is_active=True,
        )
        r3 = BusRoute(
            route_code="215-C",
            name="KR Market ↔ Banashankari ↔ Electronic City",
            name_kn="ಕೆಆರ್ ಮಾರ್ಕೆಟ್ ↔ ಎಲೆಕ್ಟ್ರಾನಿಕ್ ಸಿಟಿ",
            origin="KR Market",
            destination="Electronic City Phase 1",
            direction="Southbound",
            estimated_duration_min=50,
            is_active=True,
        )
        db.add_all([r1, r2, r3])
        db.flush()

        stops = [
            BusStop(route_id=r1.id, name="Kempegowda Bus Station (Majestic)", name_kn="ಮೆಜೆಸ್ಟಿಕ್", latitude=12.9778, longitude=77.5713, stop_order=1, landmark="Platform 12"),
            BusStop(route_id=r1.id, name="Corporation Circle", name_kn="ಕಾರ್ಪೊರೇಷನ್ ವೃತ್ತ", latitude=12.9667, longitude=77.5872, stop_order=2, landmark="BBMP Head Office"),
            BusStop(route_id=r1.id, name="MG Road Metro", name_kn="ಎಂಜಿ ರೋಡ್ ಮೆಟ್ರೋ", latitude=12.9756, longitude=77.6066, stop_order=3, landmark="Anil Kumble Circle"),
            BusStop(route_id=r1.id, name="Indiranagar 100ft Rd", name_kn="ಇಂದಿರಾನಗರ 100 ಅಡಿ ರಸ್ತೆ", latitude=12.9784, longitude=77.6408, stop_order=4, landmark="CMH Road Junction"),
            BusStop(route_id=r1.id, name="ITPL Whitefield", name_kn="ಐಟಿಪಿಎಲ್ ವೈಟ್‌ಫೀಲ್ಡ್", latitude=12.9854, longitude=77.7364, stop_order=5, landmark="Tech Park Gate"),

            BusStop(route_id=r2.id, name="Kempegowda Bus Station (Majestic)", name_kn="ಮೆಜೆಸ್ಟಿಕ್", latitude=12.9778, longitude=77.5713, stop_order=1, landmark="Vayu Vajra Bay"),
            BusStop(route_id=r2.id, name="Mekhri Circle", name_kn="ಮೇಖ್ರಿ ವೃತ್ತ", latitude=13.0124, longitude=77.5833, stop_order=2, landmark="Palace Grounds"),
            BusStop(route_id=r2.id, name="Hebbal Flyover", name_kn="ಹೆಬ್ಬಾಳ ಮೇಲ್ಸೇತುವೆ", latitude=13.0358, longitude=77.5970, stop_order=3, landmark="Outer Ring Road"),
            BusStop(route_id=r2.id, name="Yelahanka Bypass", name_kn="ಯಲಹಂಕ", latitude=13.1007, longitude=77.5963, stop_order=4, landmark="NH-44"),
            BusStop(route_id=r2.id, name="Kempegowda International Airport", name_kn="ವಿಮಾನ ನಿಲ್ದಾಣ", latitude=13.1986, longitude=77.7066, stop_order=5, landmark="Terminal 1"),

            BusStop(route_id=r3.id, name="KR Market", name_kn="ಕೆಆರ್ ಮಾರ್ಕೆಟ್", latitude=12.9636, longitude=77.5767, stop_order=1, landmark="Victoria Hospital Gate"),
            BusStop(route_id=r3.id, name="Lalbagh Main Gate", name_kn="ಲಾಲ್‌ಬಾಗ್ ಮುಖ್ಯ ದ್ವಾರ", latitude=12.9507, longitude=77.5848, stop_order=2, landmark="Botanical Garden"),
            BusStop(route_id=r3.id, name="Silk Board Junction", name_kn="ಸಿಲ್ಕ್ ಬೋರ್ಡ್", latitude=12.9177, longitude=77.6238, stop_order=3, landmark="ORR Flyover"),
            BusStop(route_id=r3.id, name="Electronic City Phase 1", name_kn="ಎಲೆಕ್ಟ್ರಾನಿಕ್ ಸಿಟಿ", latitude=12.8452, longitude=77.6602, stop_order=4, landmark="Infosys Gate"),
        ]
        db.add_all(stops)
        db.flush()

        # Registered fleet vehicles start with is_tracking_active=False and last_lat=None
        # so NO fabricated GPS positions are ever displayed until a real driver starts GPS sharing!
        if db.query(Bus).count() == 0:
            db.add_all([
                Bus(bus_number="KA-01-F-3351", registration_number="KA01F3351", route_id=r1.id, capacity=50, operating_status="idle", availability="available", is_tracking_active=False),
                Bus(bus_number="KA-57-F-0901", registration_number="KA57F0901", route_id=r2.id, capacity=42, operating_status="idle", availability="available", is_tracking_active=False),
                Bus(bus_number="KA-01-F-2158", registration_number="KA01F2158", route_id=r3.id, capacity=48, operating_status="idle", availability="available", is_tracking_active=False),
            ])

    # 4. Registered Ambulances (start offline/no fake GPS until driver goes on duty)
    if db.query(Ambulance).count() == 0:
        db.add_all([
            Ambulance(vehicle_number="KA-01-G-1081", provider_name="CityConnect Verified EMS - Central", vehicle_type="ALS", is_verified=True, availability_status="available", is_tracking_active=False),
            Ambulance(vehicle_number="KA-01-G-1082", provider_name="CityConnect Verified EMS - East", vehicle_type="ICU", is_verified=True, availability_status="available", is_tracking_active=False),
        ])

    # 5. Optional demo accounts for testing (only when explicitly invoked via CLI or test helper)
    if include_demo_accounts:
        demo_users = [
            ("Admin Coordinator", "admin@cityconnect.local", "+919000000001", "Admin@1234", "admin", None),
            ("Asha Passenger", "passenger@cityconnect.local", "+919000000002", "User@1234", "passenger", None),
            ("Kiran Visually Impaired", "blind@cityconnect.local", "+919000000003", "User@1234", "visually_impaired", None),
            ("Ramesh Bus Driver", "busdriver@cityconnect.local", "+919000000004", "Driver@1234", "bus_driver", ("bus", "DL-KA01-2019-001", "BUS-101")),
            ("Dr. Priya Ambulance Driver", "ambdriver@cityconnect.local", "+919000000005", "Driver@1234", "ambulance_driver", ("ambulance", "DL-KA01-2020-108", "EMS-108")),
        ]
        for name, email, phone, pwd, role, driver_meta in demo_users:
            existing = db.query(User).filter(User.email == email).first()
            if existing:
                continue
            u = User(full_name=name, email=email, phone=phone, password_hash=hash_password(pwd), role=role, preferred_language="en")
            db.add(u)
            db.flush()
            db.add(UserPreference(user_id=u.id, theme="dark", language="en"))
            if role in ("passenger", "visually_impaired"):
                db.add(TrustedContact(user_id=u.id, name="Family Emergency Contact", phone="+919845000112", relationship_label="Family", notify_on_sos=True, share_live_location=True))
            if driver_meta:
                d_type, lic, badge = driver_meta
                drv = Driver(user_id=u.id, driver_type=d_type, license_number=lic, badge_id=badge, is_verified=True, is_on_duty=False, current_status="offline")
                db.add(drv)
                db.flush()
                if d_type == "bus":
                    bus = db.query(Bus).filter(Bus.driver_id.is_(None)).first()
                    if bus:
                        bus.driver_id = drv.id
                elif d_type == "ambulance":
                    amb = db.query(Ambulance).filter(Ambulance.driver_id.is_(None)).first()
                    if amb:
                        amb.driver_id = drv.id

    db.commit()


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        seed_reference_data(session, include_demo_accounts=True)
    print("Database seeded successfully with reference data and demo test accounts.")
