from multiprocessing import freeze_support

from portfolio_management.db.seed import main


if __name__ == "__main__":
    freeze_support()
    main()
