{{ config(
    materialized='table'
) }}

select distinct
  id,
  username,
  email,
  now() as load_timestamp
from {{ source('raw', 'raw_users') }}
