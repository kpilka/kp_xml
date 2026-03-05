{{ config(materialized='table') }}

with source as (

    select * 
    from {{ source('raw', 'etd_products_simple') }}

),

renamed as (

    select
        "RduPrdId"          as rduprdid,
        name                as product_name,
        "ActFlg"              as product_status,
        "PrdTp"               as product_type,
        load_timestamp      as loaded_at

    from source

)

select * from renamed