{{ config(
    materialized='table'
) }}

SELECT
  stage_carts.user_id,
  stage_carts.cart_date,
  sum(stage_carts.quantity * stage_products.price) AS total_spend
FROM {{ ref('stage_carts') }} AS stage_carts
JOIN {{ ref('stage_products') }} AS stage_products
  ON stage_carts.product_id = stage_products.id
  group by user_id, cart_date