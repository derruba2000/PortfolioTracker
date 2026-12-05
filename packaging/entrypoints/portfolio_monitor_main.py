from multiprocessing import freeze_support

from portfolio_management.services.alerts import main


if __name__ == "__main__":
    freeze_support()
    main()
