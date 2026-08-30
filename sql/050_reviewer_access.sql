-- A copied Streamlit URL is not anonymous access: the reviewer must authenticate
-- to this Snowflake account and have a role with USAGE on the Streamlit object.
--
-- Run this file only when external reviewers do not already have suitable users.
-- Never commit the real password. Replace the placeholder immediately before
-- execution, then discard the edited copy or restore the placeholder.

USE ROLE CENSUS_CHAT_APP_OWNER_ROLE;

-- Idempotently reproduce the "View only" role shown in the Share dialog.
GRANT USAGE ON STREAMLIT CENSUS_CHAT.APP.CENSUS_CHAT
  TO ROLE CENSUS_CHAT_VIEWER_ROLE;

USE ROLE SECURITYADMIN;

CREATE USER IF NOT EXISTS CENSUS_CHAT_REVIEWER
  TYPE = PERSON
  PASSWORD = 'Placeholder'  
  DEFAULT_ROLE = CENSUS_CHAT_VIEWER_ROLE
  DAYS_TO_EXPIRY = 14
  ALLOWED_INTERFACES = ('STREAMLIT')
  COMMENT = 'Temporary reviewer for the Snowflake candidate homework';

GRANT ROLE CENSUS_CHAT_VIEWER_ROLE TO USER CENSUS_CHAT_REVIEWER;

-- Verification: confirm the user has only the intended application role.
SHOW GRANTS TO USER CENSUS_CHAT_REVIEWER;
SHOW GRANTS TO ROLE CENSUS_CHAT_VIEWER_ROLE;

-- Cleanup after evaluation (run deliberately; do not include it in deployment automation):
-- ALTER USER CENSUS_CHAT_REVIEWER SET DISABLED = TRUE;
-- DROP USER CENSUS_CHAT_REVIEWER;
