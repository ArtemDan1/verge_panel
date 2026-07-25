import threading

# Set while a DB restore is in progress. Background loops skip their work and
# the DB import releases all app connections so pg_restore's DROP/CREATE is not
# blocked by the app's open transactions.
restore_lock = threading.Event()
