Tags leak between unrelated requests
After one request adds the tag "x", a later request that adds "y" ends up with both `["x", "y"]`. Each call without an explicit list should start fresh.
