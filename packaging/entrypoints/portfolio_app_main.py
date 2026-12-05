from multiprocessing import freeze_support

from portfolio_management.app import main


if __name__ == "__main__":
    freeze_support()
    main()
