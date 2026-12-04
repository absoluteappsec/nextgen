from catalog_views import current, archive
from router import route
from sort_policy import check_sort

route("GET", "/catalog", check_sort, current)
route("GET", "/catalog/archive", archive)
