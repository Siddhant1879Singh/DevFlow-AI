from pagination import paginate


def test_paginate_first_page():
    items = list(range(1, 21))
    assert paginate(items, page=1, page_size=5) == [1, 2, 3, 4, 5]


def test_paginate_second_page():
    items = list(range(1, 21))
    assert paginate(items, page=2, page_size=5) == [6, 7, 8, 9, 10]
