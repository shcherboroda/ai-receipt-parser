import logging


def configureLogging(
    logLevel: str,
) -> None:
    logging.basicConfig(
        level=logLevel.upper(),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
