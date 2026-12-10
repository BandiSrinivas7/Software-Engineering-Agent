Environment variables don't override the config file, and nested settings get clobbered
Setting DB_PORT via the environment is ignored when the config file also sets it, and overriding only `db.host` in the file wipes out `db.port` from the defaults. Expected precedence is env > file > defaults, with nested sections merged key by key.
