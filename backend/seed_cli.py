from backend.models.database import seed_from_csv


def main() -> None:
    ids = seed_from_csv()
    print(f"Seeded {len(ids)} prospects from data/prospects.csv." if ids else "Prospects already exist; nothing to do.")


if __name__ == "__main__":
    main()
