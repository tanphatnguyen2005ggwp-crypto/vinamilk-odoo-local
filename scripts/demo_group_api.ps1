[CmdletBinding()]
param(
    [string]$ConfigPath = '',
    [ValidatePattern('^A47-GROUP-[A-Za-z0-9-]{1,48}$')]
    [string]$DemoCode = 'A47-GROUP-20261207-01',
    [switch]$ExportPostman
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$taskRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if (-not $ConfigPath) { $ConfigPath = Join-Path $taskRoot 'output\api-local.env' }
$taskOutput = Join-Path $taskRoot 'output'
$taskResultPath = Join-Path $taskOutput 'api-group-result.json'
$taskUtf8 = New-Object Text.UTF8Encoding($false)
$taskChecks = New-Object 'System.Collections.Generic.List[object]'
$taskRpcId = 0
$taskUid = 0
$taskApi = @{}
$taskStarted = [DateTime]::UtcNow.ToString('o')

function Save-Json([object]$Value, [string]$Path) {
    [IO.File]::WriteAllText($Path, (ConvertTo-Json -InputObject $Value -Depth 35), $taskUtf8)
}

function Add-Check([string]$Name, [bool]$Passed) {
    $taskChecks.Add([ordered]@{ name = $Name; passed = $Passed })
    if (-not $Passed) { throw ('Check failed: ' + $Name) }
    Write-Host ('PASS  ' + $Name)
}

function Send-ApiRpc([string]$Service, [string]$Method, [object[]]$Arguments) {
    $script:taskRpcId++
    $taskBody = [ordered]@{
        jsonrpc = '2.0'; method = 'call'; id = $script:taskRpcId
        params = [ordered]@{ service = $Service; method = $Method; args = $Arguments }
    }
    $taskJson = ConvertTo-Json -InputObject $taskBody -Depth 30 -Compress
    try {
        $taskReply = Invoke-RestMethod -Uri $taskEndpoint -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($taskJson)) -TimeoutSec 30
    } catch {
        # Never print the request body: object calls contain the API credential.
        throw 'HTTP request failed. Check that the local Odoo service is running and its URL is correct.'
    }
    if (-not $taskReply -or $taskReply.jsonrpc -ne '2.0' -or $taskReply.id -ne $script:taskRpcId) {
        throw 'Invalid JSON-RPC response envelope.'
    }
    return $taskReply
}

function Get-RpcResult([object]$Reply) {
    if ($Reply.PSObject.Properties.Name -contains 'error') {
        # Odoo can return an RPC error with HTTP 200. Report only its class.
        $taskErrorType = 'UnknownRpcError'
        if ($Reply.error.data -and ($Reply.error.data.PSObject.Properties.Name -contains 'name')) {
            $taskErrorType = [string]$Reply.error.data.name
        }
        throw ('Odoo JSON-RPC error: ' + $taskErrorType)
    }
    if (-not ($Reply.PSObject.Properties.Name -contains 'result')) { throw 'JSON-RPC result is missing.' }
    return $Reply.result
}

function Invoke-OdooMethod([string]$Model, [string]$Method, [object[]]$MethodArgs, [hashtable]$Kwargs = @{}) {
    return (Send-ApiRpc -Service 'object' -Method 'execute_kw' -Arguments @(
        $taskApi.ODOO_API_DB, [int]$script:taskUid, $taskApi.ODOO_API_PASSWORD,
        $Model, $Method, $MethodArgs, $Kwargs
    ))
}

function Convert-HtmlPlain([string]$Value) {
    return [Net.WebUtility]::HtmlDecode([regex]::Replace($Value, '<[^>]+>', '')).Trim()
}

function Test-AccessDenied([object]$Reply) {
    if (-not ($Reply.PSObject.Properties.Name -contains 'error')) { return $false }
    if (-not $Reply.error.data) { return $false }
    return ($Reply.error.data.name -eq 'odoo.exceptions.AccessError')
}

try {
    if (-not (Test-Path -LiteralPath $taskOutput)) { New-Item -ItemType Directory -Path $taskOutput | Out-Null }
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) {
        throw 'Missing local API config. Configure the local API demo account before running this script.'
    }
    foreach ($taskLine in [IO.File]::ReadAllLines([IO.Path]::GetFullPath($ConfigPath))) {
        if ([string]::IsNullOrWhiteSpace($taskLine) -or $taskLine.TrimStart().StartsWith('#')) { continue }
        if ($taskLine -notmatch '^(ODOO_API_URL|ODOO_API_DB|ODOO_API_LOGIN|ODOO_API_PASSWORD)=(.*)$') {
            throw 'Invalid API config line. Expected KEY=value without shell commands or quotes.'
        }
        if ($taskApi.ContainsKey($Matches[1])) { throw 'Duplicate API config key.' }
        $taskApi[$Matches[1]] = $Matches[2]
    }
    foreach ($taskRequired in @('ODOO_API_URL', 'ODOO_API_DB', 'ODOO_API_LOGIN', 'ODOO_API_PASSWORD')) {
        if (-not $taskApi.ContainsKey($taskRequired) -or [string]::IsNullOrWhiteSpace($taskApi[$taskRequired])) {
            throw ('Missing API setting: ' + $taskRequired)
        }
    }
    $taskUrl = [Uri]$taskApi.ODOO_API_URL
    if (-not $taskUrl.IsAbsoluteUri -or $taskUrl.Scheme -notin @('http','https') -or -not $taskUrl.IsLoopback -or $taskUrl.UserInfo -or $taskUrl.Query -or $taskUrl.Fragment -or $taskUrl.AbsolutePath -ne '/') {
        throw 'The demo accepts only a local loopback Odoo URL without credentials, path, query or fragment.'
    }
    if ($taskApi.ODOO_API_DB -notmatch '^[a-z][a-z0-9_]{0,62}$') { throw 'Invalid Odoo database name.' }
    $taskEndpoint = $taskApi.ODOO_API_URL.TrimEnd('/') + '/jsonrpc'
    $taskVersion = Get-RpcResult (Send-ApiRpc -Service 'common' -Method 'version' -Arguments @())
    Add-Check 'Discover Odoo version' ($taskVersion.server_version -like '18.*')

    $script:taskUid = [int](Get-RpcResult (Send-ApiRpc -Service 'common' -Method 'authenticate' -Arguments @(
        $taskApi.ODOO_API_DB, $taskApi.ODOO_API_LOGIN, $taskApi.ODOO_API_PASSWORD, @{}
    )))
    Add-Check 'Authenticate API account' ($script:taskUid -gt 0)

    $taskFieldNames = @('name','type','user_id','email_from','description','team_id','source_id','stage_id')
    $taskFields = Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'fields_get' -MethodArgs (,$taskFieldNames) -Kwargs @{ attributes = @('string','type','required','readonly') })
    Add-Check 'Discover crm.lead schema through fields_get' (($taskFields.PSObject.Properties.Name -contains 'name') -and ($taskFields.PSObject.Properties.Name -contains 'user_id'))

    $taskLeadName = $DemoCode + ' · Tư vấn sản phẩm Vinamilk qua API'
    $taskDomain = @(@('name','=',$taskLeadName), @('user_id','=',[int]$script:taskUid))
    $taskExisting = @(Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'search_read' -MethodArgs (,$taskDomain) -Kwargs @{ fields = @('id','name','user_id'); limit = 2 }))
    if ($taskExisting.Count -gt 1) { throw 'Duplicate demo leads found. Review them in Odoo before continuing.' }
    $taskCreated = $false
    if ($taskExisting.Count -eq 0) {
        $taskLeadValues = @{
            name = $taskLeadName; type = 'lead'; user_id = [int]$script:taskUid
            email_from = 'api-demo@example.invalid'
            description = 'DỮ LIỆU DEMO A4.7 NHÓM. Tiếp nhận yêu cầu tư vấn sản phẩm Vinamilk bằng JSON-RPC. Chưa phải khách hàng hoặc đơn hàng thực tế.'
        }
        $taskLeadId = [int](Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'create' -MethodArgs @($taskLeadValues)))
        $taskCreated = $true
    } else { $taskLeadId = [int]$taskExisting[0].id }
    Add-Check 'Create or reuse the dedicated group demo lead' ($taskLeadId -gt 0)

    $taskReadFields = @('id','name','type','user_id','email_from','description')
    $taskBefore = @(Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'read' -MethodArgs (,@($taskLeadId)) -Kwargs @{ fields = $taskReadFields }))
    Add-Check 'Read back the API lead and its owner' ($taskBefore.Count -eq 1 -and $taskBefore[0].name -eq $taskLeadName -and $taskBefore[0].user_id[0] -eq $script:taskUid)
    $taskUpdatedDescription = 'DỮ LIỆU DEMO A4.7 NHÓM. Đã gọi API create/search_read/read/write. Nhu cầu minh họa: tư vấn sản phẩm Vinamilk. Hồ sơ chỉ phục vụ kiểm thử trên máy local.'
    $taskWritten = Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'write' -MethodArgs @(@($taskLeadId), @{ description = $taskUpdatedDescription }))
    Add-Check 'Update the demo lead through write' ($taskWritten -eq $true)
    $taskAfter = @(Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'read' -MethodArgs (,@($taskLeadId)) -Kwargs @{ fields = $taskReadFields }))
    Add-Check 'Verify the saved update through read' ($taskAfter.Count -eq 1 -and (Convert-HtmlPlain $taskAfter[0].description) -eq $taskUpdatedDescription)

    $taskAllVisible = @(Get-RpcResult (Invoke-OdooMethod -Model 'crm.lead' -Method 'search_read' -MethodArgs (,@()) -Kwargs @{ fields = @('id','user_id'); limit = 1000 }))
    $taskOtherOwners = @($taskAllVisible | Where-Object { -not $_.user_id -or $_.user_id[0] -ne $script:taskUid })
    Add-Check 'CRM record rule exposes only leads owned by the API account' ($taskAllVisible.Count -gt 0 -and $taskOtherOwners.Count -eq 0)
    $taskInvalidAuth = Get-RpcResult (Send-ApiRpc -Service 'common' -Method 'authenticate' -Arguments @(
        $taskApi.ODOO_API_DB, $taskApi.ODOO_API_LOGIN, 'A47-Invalid-Credential-Do-Not-Use', @{}
    ))
    Add-Check 'Invalid credentials are rejected' ($taskInvalidAuth -eq $false)
    $taskFinanceReply = Invoke-OdooMethod -Model 'vinamilk.value.analysis' -Method 'search_read' -MethodArgs (,@()) -Kwargs @{ fields = @('id','name'); limit = 1 }
    Add-Check 'Financial analysis is denied with an AccessError' (Test-AccessDenied $taskFinanceReply)
    $taskSettingsReply = Invoke-OdooMethod -Model 'ir.config_parameter' -Method 'search_read' -MethodArgs (,@()) -Kwargs @{ fields = @('key'); limit = 1 }
    Add-Check 'System configuration is denied with an AccessError' (Test-AccessDenied $taskSettingsReply)

    Save-Json -Path $taskResultPath -Value ([ordered]@{
        criterion = 'A4.7 - Nhom'; passed = $true; checked_at_utc = [DateTime]::UtcNow.ToString('o')
        endpoint = $taskEndpoint; database = $taskApi.ODOO_API_DB; login = $taskApi.ODOO_API_LOGIN
        odoo_version = $taskVersion.server_version; uid = $script:taskUid
        demo_code = $DemoCode; lead_id = $taskLeadId; lead_name = $taskLeadName; created_new = $taskCreated
        methods = @('common.version','common.authenticate','crm.lead.fields_get','crm.lead.search_read','crm.lead.create','crm.lead.read','crm.lead.write')
        discovered_fields = $taskFields; visible_own_leads = $taskAllVisible.Count; checks = $taskChecks.ToArray()
        rerun_scope = 'Exact-name lookup avoids duplicate demo leads in sequential runs. This is not a production concurrency/idempotency guarantee.'
    })
    if ($ExportPostman) {
        $taskEnvironmentValues = @(
            @{ key='base_url'; value=$taskApi.ODOO_API_URL.TrimEnd('/'); enabled=$true; type='default' },
            @{ key='db'; value=$taskApi.ODOO_API_DB; enabled=$true; type='default' },
            @{ key='login'; value=$taskApi.ODOO_API_LOGIN; enabled=$true; type='default' },
            @{ key='password'; value=$taskApi.ODOO_API_PASSWORD; enabled=$true; type='secret' },
            @{ key='uid'; value=[string]$script:taskUid; enabled=$true; type='default' },
            @{ key='demo_code'; value=$DemoCode; enabled=$true; type='default' },
            @{ key='lead_id'; value=[string]$taskLeadId; enabled=$true; type='default' }
        )
        Save-Json -Path (Join-Path $taskOutput 'Vinamilk_A47.postman_environment.local.json') -Value ([ordered]@{
            name='Vinamilk A4.7 - LOCAL PRIVATE'; values=$taskEnvironmentValues; _postman_variable_scope='environment'
        })
        Write-Host 'Private Postman environment exported under output/. Keep this local file out of Git.'
    }
    Write-Host ('Lead ID: ' + $taskLeadId + ' | ' + $taskLeadName)
    Write-Host ('Sanitized result: ' + $taskResultPath)
} catch {
    if (Test-Path -LiteralPath $taskOutput) {
        Save-Json -Path $taskResultPath -Value ([ordered]@{
            criterion='A4.7 - Nhom'; passed=$false; started_at_utc=$taskStarted
            checks=$taskChecks.ToArray(); failure='The demo stopped. Review the concise console error; no credentials or raw server traceback were saved.'
        })
    }
    Write-Error $_.Exception.Message
    exit 1
}
