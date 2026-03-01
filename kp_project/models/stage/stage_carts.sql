{{ config(
    materialized='table'
) }}

-- Flatten the nested products array in raw_carts into individual rows with product_id and quantity
SELECT distinct
  raw_carts.id                          AS id,
  raw_carts."userId"                    AS user_id,          
  raw_carts."date"                      AS cart_date,       
  (item->>'productId')::int     AS product_id,
  (item->>'quantity')::int      AS quantity,
  now() as load_timestamp
FROM {{ source('raw', 'raw_carts') }} AS raw_carts
CROSS JOIN LATERAL jsonb_array_elements(raw_carts.products::jsonb) AS item