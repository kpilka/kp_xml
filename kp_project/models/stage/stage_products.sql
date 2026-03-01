{{ config(
    materialized='table'
) }}

select distinct
  id,
  title,
  price,
  description,
  category,
  image,
  now() as load_timestamp
from {{ source('raw', 'raw_products') }}
