{{ config(materialized='table') }}

with source as (

    select *
    from {{ source('raw', 'etd_contracts_simple') }}

),

renamed as (

    select
        id as contract_id,
        "RduSecId"        as rdusecid,
        "RduPrdId"        as rduprdid,
        "load_timestamp"  as loaded_at

    from source

)

select * from renamed