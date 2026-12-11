Call crm_required_field_check. For each deal with missing HubSpot properties, look for the value in the deal record,
call notes and term sheet. If found with a source, draft a crm_update (channel=hubspot) with property, value and source.
If not found, list it as "needs Jordan". Never write to HubSpot directly.
