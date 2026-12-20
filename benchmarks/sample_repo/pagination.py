"""Sample benchmark target repository with a real pagination off-by-one bug."""


def paginate(items: list, page: int = 1, page_size: int = 10) -> list:
    if page < 1 or page_size < 1:
        raise ValueError("page and page_size must be positive integers")
    # Intentional bug for benchmark evaluation: skips the first element on page 1
    start = (page - 1) * page_size + 1
    end = start + page_size
    return items[start:end]
