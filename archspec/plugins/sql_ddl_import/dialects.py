"""Supported SQL dialect names and logical type mappings."""
DIALECTS={"postgresql","mysql","mssql","oracle"}
COMMON={"int":"INT","integer":"INT","smallint":"INT","bigint":"INT","decimal":"DECIMAL","numeric":"DECIMAL",
        "char":"STRING","varchar":"STRING","character":"STRING","character varying":"STRING","text":"STRING",
        "date":"DATETIME","timestamp":"DATETIME","datetime":"DATETIME","boolean":"BOOL","bool":"BOOL","uuid":"UUID"}
VENDOR={
 "postgresql":{"serial":"INT","bigserial":"INT","smallserial":"INT","timestamp without time zone":"DATETIME","timestamp with time zone":"DATETIME","timestamptz":"DATETIME"},
 "mysql":{"tinyint":"INT","mediumint":"INT","longtext":"STRING","mediumtext":"STRING","tinytext":"STRING","nchar":"STRING","nvarchar":"STRING"},
 "mssql":{"uniqueidentifier":"UUID","nvarchar":"STRING","nchar":"STRING","ntext":"STRING","tinyint":"INT","bit":"BOOL","datetime2":"DATETIME","smalldatetime":"DATETIME","datetimeoffset":"DATETIME","money":"DECIMAL","smallmoney":"DECIMAL"},
 "oracle":{"varchar2":"STRING","nvarchar2":"STRING","nchar":"STRING","clob":"STRING","nclob":"STRING","number":"DECIMAL","timestamp with time zone":"DATETIME","timestamp with local time zone":"DATETIME"}
}
