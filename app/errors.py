"""Problems that the visitor should read. main.py turns them into responses."""


class AppError(Exception):
    status = 400


class NotFoundError(AppError):
    status = 404


class LimitReachedError(AppError):
    status = 429
