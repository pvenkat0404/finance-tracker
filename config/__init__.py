import pymysql

# Tell Django to use PyMySQL as the MySQL driver (MySQLdb drop-in replacement).
# Satisfy Django's minimum mysqlclient version check cleanly.
pymysql.version_info = (2, 2, 7, "final", 0)
pymysql.install_as_MySQLdb()
