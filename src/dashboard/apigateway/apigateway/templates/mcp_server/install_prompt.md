{% if public or personal %}Only if the user requests installation, add {{ name }} to the current MCP client using its native configuration format.
Transport: {% if streamable_http %}Streamable HTTP{% else %}SSE{% endif %}
URL: {{ url }}
{% if headers %}Before installing, verify that X-Bk-Tenant-Id in install.headers matches the target tenant. Stop if unsure or mismatched. Otherwise include all install.headers.
{% endif %}{% if public %}Prefer OAuth2 in a compatible client. Guide the user through browser authorization without manual authentication headers.
{% endif %}{% if personal %}{% if public %}Alternatively, use{% else %}Use{% endif %} a BlueKing personal token authorized for this server. Set Authorization: Bearer <personal_token> via the client's secret store. Never print the token. See {{ personal_token_doc_url }}
{% endif %}Do not add X-Bkapi-Authorization. Preserve existing entries and avoid duplicates.
Reconnect and verify with tools/list. If setup fails, share {{ detail_url }}
{% else %}Do not install automatically. This server requires application credentials. Refer the user to {{ detail_url }} for permissions and manual setup.
{% endif %}
