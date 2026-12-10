Pagination skips the first page of results
Page 1 of the product list is missing its first items: `paginate([0..9], 1, 3)` returns `[3, 4, 5]` instead of `[0, 1, 2]`. Pages are documented as 1-indexed.
