-- Curated serving layer for the live-verified 2020 SafeGraph objects.
-- IMPORTANT: verify every quoted table and column name with 010_discover_source.sql first.
-- Patch this file to the discovered schema before executing it.

USE ROLE CENSUS_CHAT_BUILDER_ROLE;
USE WAREHOUSE CENSUS_CHAT_WH;

SET SOURCE_DB = 'US_OPEN_CENSUS_DATA_NEIGHBORHOOD_INSIGHTS_FREE_DATASET';
SET B01_TABLE = $SOURCE_DB || '.PUBLIC."2020_CBG_B01"';
SET B02_TABLE = $SOURCE_DB || '.PUBLIC."2020_CBG_B02"';
SET B03_TABLE = $SOURCE_DB || '.PUBLIC."2020_CBG_B03"';
SET FIPS_TABLE = $SOURCE_DB || '.PUBLIC."2020_METADATA_CBG_FIPS_CODES"';

CREATE OR REPLACE TRANSIENT TABLE CENSUS_CHAT.DATA.POPULATION_CBG AS
WITH CLEANED AS (
  SELECT
    B01.CENSUS_BLOCK_GROUP::VARCHAR AS CBG_ID,
    LEFT(B01.CENSUS_BLOCK_GROUP::VARCHAR, 2) AS STATE_FIPS,
    SUBSTR(B01.CENSUS_BLOCK_GROUP::VARCHAR, 3, 3) AS COUNTY_FIPS,
    IFF(B01."B01001e1" < 0, NULL, B01."B01001e1")::NUMBER AS TOTAL_POPULATION,
    IFF(B01."B01001e2" < 0, NULL, B01."B01001e2")::NUMBER AS MALE_POPULATION,
    IFF(B01."B01001e26" < 0, NULL, B01."B01001e26")::NUMBER AS FEMALE_POPULATION,
    IFF(B02."B02001e2" < 0, NULL, B02."B02001e2")::NUMBER AS WHITE_ALONE,
    IFF(B02."B02001e3" < 0, NULL, B02."B02001e3")::NUMBER AS BLACK_ALONE,
    IFF(B02."B02001e5" < 0, NULL, B02."B02001e5")::NUMBER AS ASIAN_ALONE,
    IFF(B03."B03003e3" < 0, NULL, B03."B03003e3")::NUMBER AS HISPANIC_OR_LATINO
  FROM IDENTIFIER($B01_TABLE) AS B01
  INNER JOIN IDENTIFIER($B02_TABLE) AS B02
    ON B02.CENSUS_BLOCK_GROUP = B01.CENSUS_BLOCK_GROUP
  INNER JOIN IDENTIFIER($B03_TABLE) AS B03
    ON B03.CENSUS_BLOCK_GROUP = B01.CENSUS_BLOCK_GROUP
),
COUNTY_DIM AS (
  SELECT DISTINCT
    LPAD(STATE_FIPS::VARCHAR, 2, '0') AS STATE_FIPS,
    LPAD(COUNTY_FIPS::VARCHAR, 3, '0') AS COUNTY_FIPS,
    STATE::VARCHAR AS STATE_CODE,
    COUNTY::VARCHAR AS COUNTY_NAME
  FROM IDENTIFIER($FIPS_TABLE)
)
SELECT
  '2020'::VARCHAR AS SOURCE_RELEASE,
  '2016-2020 ACS 5-year estimate'::VARCHAR AS SOURCE_PERIOD,
  C.CBG_ID,
  C.STATE_FIPS,
  C.COUNTY_FIPS,
  D.STATE_CODE,
  D.COUNTY_NAME,
  C.TOTAL_POPULATION,
  C.MALE_POPULATION,
  C.FEMALE_POPULATION,
  C.WHITE_ALONE,
  C.BLACK_ALONE,
  C.ASIAN_ALONE,
  C.HISPANIC_OR_LATINO
FROM CLEANED AS C
LEFT JOIN COUNTY_DIM AS D
  ON D.STATE_FIPS = C.STATE_FIPS
 AND D.COUNTY_FIPS = C.COUNTY_FIPS;

-- State names are intentionally derived from a controlled, inspectable mapping instead of
-- model memory. Keeping this as a transient reference table makes the serving-layer lineage
-- reproducible when individual statements are rerun in a later session.
CREATE OR REPLACE TRANSIENT TABLE CENSUS_CHAT.DATA.STATE_NAMES (
  STATE_FIPS VARCHAR NOT NULL,
  STATE_CODE VARCHAR NOT NULL,
  STATE_NAME VARCHAR NOT NULL
);

-- This mapping includes the 50 states and the District of Columbia.
INSERT INTO CENSUS_CHAT.DATA.STATE_NAMES (STATE_FIPS, STATE_CODE, STATE_NAME)
SELECT COLUMN1, COLUMN2, COLUMN3
FROM VALUES
  ('01','AL','Alabama'), ('02','AK','Alaska'), ('04','AZ','Arizona'),
  ('05','AR','Arkansas'), ('06','CA','California'), ('08','CO','Colorado'),
  ('09','CT','Connecticut'), ('10','DE','Delaware'), ('11','DC','District of Columbia'),
  ('12','FL','Florida'), ('13','GA','Georgia'), ('15','HI','Hawaii'),
  ('16','ID','Idaho'), ('17','IL','Illinois'), ('18','IN','Indiana'),
  ('19','IA','Iowa'), ('20','KS','Kansas'), ('21','KY','Kentucky'),
  ('22','LA','Louisiana'), ('23','ME','Maine'), ('24','MD','Maryland'),
  ('25','MA','Massachusetts'), ('26','MI','Michigan'), ('27','MN','Minnesota'),
  ('28','MS','Mississippi'), ('29','MO','Missouri'), ('30','MT','Montana'),
  ('31','NE','Nebraska'), ('32','NV','Nevada'), ('33','NH','New Hampshire'),
  ('34','NJ','New Jersey'), ('35','NM','New Mexico'), ('36','NY','New York'),
  ('37','NC','North Carolina'), ('38','ND','North Dakota'), ('39','OH','Ohio'),
  ('40','OK','Oklahoma'), ('41','OR','Oregon'), ('42','PA','Pennsylvania'),
  ('44','RI','Rhode Island'), ('45','SC','South Carolina'),
  ('46','SD','South Dakota'), ('47','TN','Tennessee'), ('48','TX','Texas'),
  ('49','UT','Utah'), ('50','VT','Vermont'), ('51','VA','Virginia'),
  ('53','WA','Washington'), ('54','WV','West Virginia'), ('55','WI','Wisconsin'),
  ('56','WY','Wyoming');

-- This is intentionally a single-grain serving table. State, county, and US answers aggregate
-- these CBG rows at query time, so a missing geography filter can never double count pre-aggregated
-- rows. The controlled inner join limits the modeled universe to the 50 states and DC.
CREATE OR REPLACE TRANSIENT TABLE CENSUS_CHAT.DATA.POPULATION_CBG_SERVING AS
SELECT
  C.SOURCE_RELEASE,
  C.SOURCE_PERIOD,
  C.CBG_ID,
  C.STATE_FIPS,
  C.COUNTY_FIPS,
  S.STATE_CODE,
  S.STATE_NAME,
  C.COUNTY_NAME,
  C.TOTAL_POPULATION,
  C.MALE_POPULATION,
  C.FEMALE_POPULATION,
  C.WHITE_ALONE,
  C.BLACK_ALONE,
  C.ASIAN_ALONE,
  C.HISPANIC_OR_LATINO
FROM CENSUS_CHAT.DATA.POPULATION_CBG AS C
INNER JOIN CENSUS_CHAT.DATA.STATE_NAMES AS S
  ON S.STATE_FIPS = C.STATE_FIPS;

COMMENT ON TABLE CENSUS_CHAT.DATA.POPULATION_CBG_SERVING IS
  'Single-grain 2016-2020 ACS CBG estimates derived from SafeGraph data for the 50 states and District of Columbia. Higher geographies are query-time sums.';

GRANT SELECT ON TABLE CENSUS_CHAT.DATA.POPULATION_CBG_SERVING
  TO ROLE CENSUS_CHAT_APP_OWNER_ROLE;

-- Join-cardinality evidence. SOURCE_CBG_ROWS and JOINED_CBG_ROWS should match. The serving count
-- can be lower only because the controlled state mapping deliberately excludes territories.
SELECT
  (SELECT COUNT(*) FROM IDENTIFIER($B01_TABLE)) AS SOURCE_CBG_ROWS,
  (SELECT COUNT(*) FROM CENSUS_CHAT.DATA.POPULATION_CBG) AS JOINED_CBG_ROWS,
  (SELECT COUNT(*) FROM CENSUS_CHAT.DATA.POPULATION_CBG_SERVING) AS SERVING_CBG_ROWS;
