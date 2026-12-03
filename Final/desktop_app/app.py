"""Launch the Seoul Bike Digital Twin desktop application."""
import argparse
from seoul_bike.ui import run


def main():
    parser = argparse.ArgumentParser(description="Seoul Bike Digital Twin desktop application")
    parser.add_argument("--data", help="Path to SeoulBikeData.csv (optional)")
    args = parser.parse_args()
    raise SystemExit(run(args.data))


if __name__ == "__main__":
    main()
