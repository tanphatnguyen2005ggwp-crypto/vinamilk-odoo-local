[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$apiEnvPath = Join-Path $repoRoot 'output\api-local.env'
$dotEnvPath = Join-Path $repoRoot '.env'

function Read-KeyValueFile([string]$Path) {
    $map = @{}
    foreach ($raw in [IO.File]::ReadAllLines($Path)) {
        $trimmed = $raw.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
        if ($trimmed -match '^([A-Za-z0-9_]+)=(.*)$') {
            $map[$Matches[1]] = $Matches[2].Trim().Trim('"').Trim("'")
        }
    }
    return $map
}

$apiCfg = Read-KeyValueFile $apiEnvPath
$envCfg = Read-KeyValueFile $dotEnvPath

$odooUrl = ($apiCfg['ODOO_API_URL']).TrimEnd('/') + '/jsonrpc'
$odooDb = $apiCfg['ODOO_API_DB']
$adminLogin = '24521307@gm.uit.edu.vn'
$adminPassword = if ($envCfg.ContainsKey('TEAM_ADMIN_PASSWORD') -and $envCfg['TEAM_ADMIN_PASSWORD']) { $envCfg['TEAM_ADMIN_PASSWORD'] } else { 'admin' }

$script:rpcId = 0
function Invoke-OdooRpc([string]$Service, [string]$Method, [object[]]$ArgsList) {
    $script:rpcId++
    $payload = [ordered]@{
        jsonrpc = '2.0'; method = 'call'; id = $script:rpcId
        params  = [ordered]@{ service = $Service; method = $Method; args = $ArgsList }
    }
    $bytes = [System.Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $payload -Depth 25 -Compress))
    $reply = Invoke-RestMethod -Uri $odooUrl -Method Post -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 30
    if ($reply.PSObject.Properties.Name -contains 'error') {
        $errMsg = if ($reply.error.data -and $reply.error.data.message) { $reply.error.data.message } else { $reply.error.message }
        throw ("Odoo RPC Error: $errMsg")
    }
    return $reply.result
}

function Invoke-OdooModel([int]$Uid, [string]$Model, [string]$Method, [object[]]$PosArgs, [hashtable]$KwArgs = @{}) {
    return (Invoke-OdooRpc -Service 'object' -Method 'execute_kw' -ArgsList @(
        $odooDb, $Uid, $adminPassword, $Model, $Method, $PosArgs, $KwArgs
    ))
}

$adminUid = [int](Invoke-OdooRpc -Service 'common' -Method 'authenticate' -ArgsList @($odooDb, $adminLogin, $adminPassword, @{}))
if ($adminUid -le 0) { throw 'Khong xac thuc duoc tai khoan quan tri Odoo.' }

# 1. Xoa sale.order gan [WOO-ORDER]
$wooOrders = @(Invoke-OdooModel -Uid $adminUid -Model 'sale.order' -Method 'search_read' `
    -PosArgs (,@('|', @('origin', 'ilike', '[WOO-ORDER]'), @('client_order_ref', 'ilike', '[WOO-ORDER]'))) `
    -KwArgs @{ fields = @('id', 'name', 'state') })
if ($wooOrders.Count -gt 0) {
    $nonDraftIds = @($wooOrders | Where-Object { $_.state -notin @('draft', 'cancel') } | ForEach-Object { [int]$_.id })
    if ($nonDraftIds.Count -gt 0) {
        $null = Invoke-OdooModel -Uid $adminUid -Model 'sale.order' -Method 'action_cancel' -PosArgs (,$nonDraftIds)
    }
    $wooIds = @($wooOrders | ForEach-Object { [int]$_.id })
    $null = Invoke-OdooModel -Uid $adminUid -Model 'sale.order' -Method 'unlink' -PosArgs (,$wooIds)
    Write-Host ("Da xoa {0} don hang [WOO-ORDER]: {1}" -f $wooIds.Count, ($wooIds -join ', '))
} else {
    Write-Host "Khong co don hang [WOO-ORDER] ton dong."
}

# 2. Xoa crm.lead gan [WP-LEAD]
$wpLeads = @(Invoke-OdooModel -Uid $adminUid -Model 'crm.lead' -Method 'search_read' `
    -PosArgs (,@(,@('name', 'ilike', '[WP-LEAD]'))) `
    -KwArgs @{ fields = @('id', 'name'); context = @{ active_test = $false } })
if ($wpLeads.Count -gt 0) {
    $leadIds = @($wpLeads | ForEach-Object { [int]$_.id })
    $null = Invoke-OdooModel -Uid $adminUid -Model 'crm.lead' -Method 'unlink' -PosArgs (,$leadIds)
    Write-Host ("Da xoa {0} lead [WP-LEAD]: {1}" -f $leadIds.Count, ($leadIds -join ', '))
} else {
    Write-Host "Khong co lead [WP-LEAD] ton dong."
}

# 3. Xoa res.partner moi tao tu [WOO-ORDER]
$wooPartners = @(Invoke-OdooModel -Uid $adminUid -Model 'res.partner' -Method 'search_read' `
    -PosArgs (,@(,@('comment', 'ilike', '[WOO-ORDER]'))) `
    -KwArgs @{ fields = @('id', 'name', 'email') })
if ($wooPartners.Count -gt 0) {
    $partnerIds = @($wooPartners | ForEach-Object { [int]$_.id })
    $pmXml = @(Invoke-OdooModel -Uid $adminUid -Model 'ir.model.data' -Method 'search_read' `
        -PosArgs (,@(@('module', '=', 'base'), @('name', '=', 'group_partner_manager'))) `
        -KwArgs @{ fields = @('res_id'); limit = 1 })
    $pmGroupId = [int]$pmXml[0].res_id
    $adminBefore = @(Invoke-OdooModel -Uid $adminUid -Model 'res.users' -Method 'read' `
        -PosArgs (,@($adminUid)) -KwArgs @{ fields = @('groups_id') })
    $hadPmGroup = (@($adminBefore[0].groups_id) -contains $pmGroupId)
    try {
        if (-not $hadPmGroup) {
            $null = Invoke-OdooModel -Uid $adminUid -Model 'res.users' -Method 'write' `
                -PosArgs @(@($adminUid), @{ groups_id = @(,@(4, $pmGroupId)) })
        }
        $null = Invoke-OdooModel -Uid $adminUid -Model 'res.partner' -Method 'unlink' -PosArgs (,$partnerIds)
        Write-Host ("Da xoa {0} khach hang test [WOO-ORDER]: {1}" -f $partnerIds.Count, ($partnerIds -join ', '))
    }
    finally {
        if (-not $hadPmGroup) {
            $null = Invoke-OdooModel -Uid $adminUid -Model 'res.users' -Method 'write' `
                -PosArgs @(@($adminUid), @{ groups_id = @(,@(3, $pmGroupId)) })
        }
    }
} else {
    Write-Host "Khong co khach hang test [WOO-ORDER] ton dong."
}

# 4. Doi soat toan ven DB 6 thang
$customers = [int](Invoke-OdooModel -Uid $adminUid -Model 'res.partner' -Method 'search_count' -PosArgs (,@(,@('customer_rank', '>', 0))))
$leads = [int](Invoke-OdooModel -Uid $adminUid -Model 'crm.lead' -Method 'search_count' -PosArgs (,@(,@('name', 'not ilike', 'A47-GROUP-'))) -KwArgs @{ context = @{ active_test = $false } })
$orders = [int](Invoke-OdooModel -Uid $adminUid -Model 'sale.order' -Method 'search_count' -PosArgs (,@()))
$confirmed = @(Invoke-OdooModel -Uid $adminUid -Model 'sale.order' -Method 'search_read' -PosArgs (,@(,@('state', 'in', @('sale', 'done')))) -KwArgs @{ fields = @('amount_total') })
$revenue = [double](($confirmed | Measure-Object -Property amount_total -Sum).Sum)

Write-Host ("DOI SOAT DB vinamilk_crm: {0} KH | {1} Lead goc | {2} Don hang | Doanh thu: {3:N0} VND" -f $customers, $leads, $orders, $revenue)
if ($customers -ne 40 -or $leads -ne 25 -or $orders -ne 72 -or [math]::Abs($revenue - 58765000.0) -ge 0.01) {
    throw "CANH BAO: So lieu lech chuan doi soat 6 thang!"
}
Write-Host "OK: Du lieu 6 thang nguyen ven 100%."
