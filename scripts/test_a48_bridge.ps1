[CmdletBinding()]
param(
    [string]$BridgeBaseUrl = 'http://127.0.0.1:18081',
    [string]$WordPressUrl = 'http://127.0.0.1:18080',
    [switch]$SkipCleanup
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$apiEnvPath = Join-Path $repoRoot 'output\api-local.env'
$dotEnvPath = Join-Path $repoRoot '.env'
$outputDir = Join-Path $repoRoot 'output'
$logsDir = Join-Path $repoRoot 'logs'
$resultJsonPath = Join-Path $outputDir 'a48-bridge-test-result.json'
$testLogPath = Join-Path $logsDir 'a48_bridge_test.log'
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

New-Item -ItemType Directory -Force -Path $outputDir | Out-Null
New-Item -ItemType Directory -Force -Path $logsDir | Out-Null

$logLines = New-Object 'System.Collections.Generic.List[string]'
function Write-TestLog([string]$Message) {
    $line = ('[{0}] {1}' -f ([DateTime]::Now.ToString('yyyy-MM-dd HH:mm:ss')), $Message)
    $logLines.Add($line)
    Write-Host $line
}

function Read-KeyValueFile([string]$Path) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Khong tim thay file cau hinh: $Path"
    }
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
$apiLogin = $apiCfg['ODOO_API_LOGIN']
$apiPassword = $apiCfg['ODOO_API_PASSWORD']
$adminLogin = '24521307@gm.uit.edu.vn'
$adminPassword = if ($envCfg.ContainsKey('TEAM_ADMIN_PASSWORD') -and $envCfg['TEAM_ADMIN_PASSWORD']) { $envCfg['TEAM_ADMIN_PASSWORD'] } else { 'admin' }

$script:rpcId = 0
function Invoke-OdooRpc([string]$Service, [string]$Method, [object[]]$ArgsList) {
    $script:rpcId++
    $payload = [ordered]@{
        jsonrpc = '2.0'
        method  = 'call'
        id      = $script:rpcId
        params  = [ordered]@{
            service = $Service
            method  = $Method
            args    = $ArgsList
        }
    }
    $bytes = [System.Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $payload -Depth 25 -Compress))
    $reply = Invoke-RestMethod -Uri $odooUrl -Method Post -ContentType 'application/json; charset=utf-8' -Body $bytes -TimeoutSec 30
    if ($reply.PSObject.Properties.Name -contains 'error') {
        $errName = if ($reply.error.data -and $reply.error.data.name) { $reply.error.data.name } else { 'OdooRpcError' }
        $errMsg = if ($reply.error.data -and $reply.error.data.message) { $reply.error.data.message } else { $reply.error.message }
        throw ("Odoo RPC Error ($errName): $errMsg")
    }
    return $reply.result
}

function Invoke-OdooModel([int]$Uid, [string]$Password, [string]$Model, [string]$Method, [object[]]$PosArgs, [hashtable]$KwArgs = @{}) {
    return (Invoke-OdooRpc -Service 'object' -Method 'execute_kw' -ArgsList @(
        $odooDb, $Uid, $Password, $Model, $Method, $PosArgs, $KwArgs
    ))
}

function Remove-OdooPartners([int]$AdminId, [string]$AdminPass, [int[]]$PartnerIds) {
    if (-not $PartnerIds -or $PartnerIds.Count -eq 0) { return }
    $pmXml = @(Invoke-OdooModel -Uid $AdminId -Password $AdminPass -Model 'ir.model.data' -Method 'search_read' `
        -PosArgs (,@(@('module', '=', 'base'), @('name', '=', 'group_partner_manager'))) -KwArgs @{ fields = @('res_id'); limit = 1 })
    $pmGroupId = [int]$pmXml[0].res_id
    $adminUserBefore = @(Invoke-OdooModel -Uid $AdminId -Password $AdminPass -Model 'res.users' -Method 'read' `
        -PosArgs (,@($AdminId)) -KwArgs @{ fields = @('groups_id') })
    $hadPmGroup = (@($adminUserBefore[0].groups_id) -contains $pmGroupId)
    try {
        if (-not $hadPmGroup) {
            $null = Invoke-OdooModel -Uid $AdminId -Password $AdminPass -Model 'res.users' -Method 'write' `
                -PosArgs @(@($AdminId), @{ groups_id = @(,@(4, $pmGroupId)) })
        }
        $null = Invoke-OdooModel -Uid $AdminId -Password $AdminPass -Model 'res.partner' -Method 'unlink' -PosArgs (,$PartnerIds)
    }
    finally {
        if (-not $hadPmGroup) {
            $null = Invoke-OdooModel -Uid $AdminId -Password $AdminPass -Model 'res.users' -Method 'write' `
                -PosArgs @(@($AdminId), @{ groups_id = @(,@(3, $pmGroupId)) })
        }
    }
}

$createdLeadIds = New-Object 'System.Collections.Generic.List[int]'
$createdOrderIds = New-Object 'System.Collections.Generic.List[int]'
$createdPartnerIds = New-Object 'System.Collections.Generic.List[int]'
$checks = New-Object 'System.Collections.Generic.List[object]'

function Add-Assertion([string]$Name, [bool]$Condition, [string]$Detail = '') {
    $checks.Add([ordered]@{ name = $Name; passed = $Condition; detail = $Detail })
    if (-not $Condition) {
        throw "KIEM THU THAT BAI: $Name ($Detail)"
    }
    Write-TestLog ("PASS | {0}{1}" -f $Name, $(if ($Detail) { " -> $Detail" } else { '' }))
}

$apiUid = 0
$adminUid = 0
$leadJsonResponse = $null
$leadFormResponse = $null
$wooPingResponse = $null
$wooOrderResponse = $null
$verifiedLeadJson = $null
$verifiedOrder = $null
$reconciliation = $null

try {
    Write-TestLog "Bat dau kiem thu A4.8 Bridge ($BridgeBaseUrl) -> Odoo ($odooUrl, DB=$odooDb)"

    # 0. Kiem tra ket noi WordPress (18080), Bridge Health (18081) va xac thuc Odoo
    $wpResp = Invoke-WebRequest -Uri ($WordPressUrl.TrimEnd('/') + '/wp-admin/install.php') -Method Get -UseBasicParsing -TimeoutSec 20
    $wpStatus = [int]$wpResp.StatusCode
    Add-Assertion 'WordPress container phan hoi tren cong 18080' ($wpStatus -in @(200, 301, 302)) "HTTP $wpStatus"

    $health = Invoke-RestMethod -Uri ($BridgeBaseUrl.TrimEnd('/') + '/health') -Method Get -TimeoutSec 10
    Add-Assertion 'wp_odoo_bridge /health phan hoi HTTP 200' ($health.status -eq 'ok') ("odoo_url=" + $health.odoo_url)

    $apiUid = [int](Invoke-OdooRpc -Service 'common' -Method 'authenticate' -ArgsList @($odooDb, $apiLogin, $apiPassword, @{}))
    $adminUid = [int](Invoke-OdooRpc -Service 'common' -Method 'authenticate' -ArgsList @($odooDb, $adminLogin, $adminPassword, @{}))
    Add-Assertion 'Xac thuc JSON-RPC tai khoan api.crm & admin' ($apiUid -gt 0 -and $adminUid -gt 0) "api.crm uid=$apiUid"

    $stalePartners = @(Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'res.partner' -Method 'search_read' `
        -PosArgs (,@(,@('email', '=', 'woo.order.a48@example.invalid'))) -KwArgs @{ fields = @('id') })
    if ($stalePartners.Count -gt 0) {
        $staleIds = @($stalePartners | ForEach-Object { [int]$_.id })
        Remove-OdooPartners -AdminId $adminUid -AdminPass $adminPassword -PartnerIds $staleIds
        Write-TestLog ("Da don res.partner test ton dong truoc khi chay: " + ($staleIds -join ', '))
    }

    # 1. Test WooCommerce Webhook Ping (application/x-www-form-urlencoded chua webhook_id)
    $wooPingBytes = [System.Text.Encoding]::UTF8.GetBytes('webhook_id=4801')
    $wooPingResponse = Invoke-RestMethod -Uri ($BridgeBaseUrl.TrimEnd('/') + '/webhook/woo-order') `
        -Method Post -ContentType 'application/x-www-form-urlencoded' -Body $wooPingBytes -TimeoutSec 15
    Add-Assertion 'WooCommerce form-urlencoded ping tra ve HTTP 200 OK' ($wooPingResponse.status -eq 'ok' -and $wooPingResponse.ping -eq $true) ("webhook_id=" + $wooPingResponse.webhook_id)

    # 2. Test POST /webhook/wp-lead (application/json)
    $leadPayloadObj = [ordered]@{
        ho_ten  = 'Lê Hoàng Minh Anh (Test A4.8)'
        sdt     = '0999111222'
        email   = 'wp.lead.a48.json@example.invalid'
        nhu_cau = 'Tư vấn thùng sữa tươi Vinamilk Green Farm 100% giao định kỳ cho gia đình'
    }
    $leadJsonBytes = [System.Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $leadPayloadObj -Compress))
    $leadJsonResponse = Invoke-RestMethod -Uri ($BridgeBaseUrl.TrimEnd('/') + '/webhook/wp-lead') `
        -Method Post -ContentType 'application/json; charset=utf-8' -Body $leadJsonBytes -TimeoutSec 20
    if ($leadJsonResponse.lead_id) { $createdLeadIds.Add([int]$leadJsonResponse.lead_id) }
    Add-Assertion 'POST /webhook/wp-lead (JSON) tao crm.lead thanh cong' ($leadJsonResponse.status -eq 'ok' -and [int]$leadJsonResponse.lead_id -gt 0) ("lead_id=" + $leadJsonResponse.lead_id)

    $readLeads = @(Invoke-OdooModel -Uid $apiUid -Password $apiPassword -Model 'crm.lead' -Method 'read' `
        -PosArgs (,@([int]$leadJsonResponse.lead_id)) `
        -KwArgs @{ fields = @('id', 'name', 'type', 'contact_name', 'phone', 'email_from', 'user_id', 'description') })
    $verifiedLeadJson = $readLeads[0]
    Add-Assertion 'Doi chieu crm.lead tren Odoo co tien to [WP-LEAD] va owner api.crm' `
        ($verifiedLeadJson.name.StartsWith('[WP-LEAD]') -and $verifiedLeadJson.user_id[0] -eq $apiUid -and $verifiedLeadJson.email_from -eq 'wp.lead.a48.json@example.invalid') `
        $verifiedLeadJson.name

    # 3. Test POST /webhook/wp-lead (application/x-www-form-urlencoded)
    $formBody = 'ho_ten=' + [Uri]::EscapeDataString('Phạm Quốc Bảo (Form A4.8)') +
                '&sdt=0999111333' +
                '&email=' + [Uri]::EscapeDataString('wp.lead.a48.form@example.invalid') +
                '&nhu_cau=' + [Uri]::EscapeDataString('Đăng ký tư vấn sữa bột Dielac Alpha Gold')
    $leadFormResponse = Invoke-RestMethod -Uri ($BridgeBaseUrl.TrimEnd('/') + '/webhook/wp-lead') `
        -Method Post -ContentType 'application/x-www-form-urlencoded; charset=utf-8' `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($formBody)) -TimeoutSec 20
    if ($leadFormResponse.lead_id) { $createdLeadIds.Add([int]$leadFormResponse.lead_id) }
    Add-Assertion 'POST /webhook/wp-lead (x-www-form-urlencoded) tao crm.lead thanh cong' `
        ($leadFormResponse.status -eq 'ok' -and [int]$leadFormResponse.lead_id -gt 0 -and $leadFormResponse.lead_name.StartsWith('[WP-LEAD]')) `
        ("lead_id=" + $leadFormResponse.lead_id)

    # 4. Test POST /webhook/woo-order (JSON order.created)
    $wooPayloadObj = [ordered]@{
        id            = 94801
        number        = '94801'
        status        = 'processing'
        currency      = 'VND'
        customer_note = 'Giao giờ hành chính (Đơn kiểm thử A4.8)'
        billing       = [ordered]@{
            first_name = 'Nguyễn Thảo'
            last_name  = 'Vy (Test Woo A4.8)'
            email      = 'woo.order.a48@example.invalid'
            phone      = '0999444555'
            address_1  = '45 Nguyễn Thị Minh Khai, Quận 1'
            city       = 'TP. Hồ Chí Minh'
        }
        line_items    = @(
            [ordered]@{
                name     = 'Sữa tươi tiệt trùng Vinamilk 100% Có đường (Thùng 48x180ml)'
                sku      = 'SP001'
                quantity = 2
                price    = 365000
            },
            [ordered]@{
                name     = 'Sữa tươi tiệt trùng Vinamilk 100% Ít đường (Lốc 4x180ml)'
                sku      = 'SP003'
                quantity = 3
                price    = 32000
            }
        )
    }
    $wooJsonBytes = [System.Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $wooPayloadObj -Depth 15 -Compress))
    $wooOrderResponse = Invoke-RestMethod -Uri ($BridgeBaseUrl.TrimEnd('/') + '/webhook/woo-order') `
        -Method Post -ContentType 'application/json; charset=utf-8' -Body $wooJsonBytes -TimeoutSec 25
    if ($wooOrderResponse.order_id) { $createdOrderIds.Add([int]$wooOrderResponse.order_id) }
    if ($wooOrderResponse.partner_created -and $wooOrderResponse.partner_id) { $createdPartnerIds.Add([int]$wooOrderResponse.partner_id) }

    Add-Assertion 'POST /webhook/woo-order tao res.partner moi va sale.order Draft' `
        ($wooOrderResponse.status -eq 'ok' -and [int]$wooOrderResponse.order_id -gt 0 -and $wooOrderResponse.partner_created -eq $true -and $wooOrderResponse.state -eq 'draft') `
        ("order=" + $wooOrderResponse.order_name + ", partner_id=" + $wooOrderResponse.partner_id)

    $readOrders = @(Invoke-OdooModel -Uid $apiUid -Password $apiPassword -Model 'sale.order' -Method 'read' `
        -PosArgs (,@([int]$wooOrderResponse.order_id)) `
        -KwArgs @{ fields = @('id', 'name', 'state', 'partner_id', 'user_id', 'origin', 'client_order_ref', 'note', 'amount_untaxed', 'amount_total', 'order_line') })
    $verifiedOrder = $readOrders[0]
    Add-Assertion 'Doi chieu sale.order tren Odoo co ghi chu [WOO-ORDER], 2 dong SP001/SP003, trang thai draft' `
        ($verifiedOrder.state -eq 'draft' -and $verifiedOrder.origin -like '*[WOO-ORDER]*' -and $verifiedOrder.note -like '*[WOO-ORDER]*' -and @($verifiedOrder.order_line).Count -eq 2) `
        ("name=" + $verifiedOrder.name + ", amount_total=" + $verifiedOrder.amount_total)
}
finally {
    if (-not $SkipCleanup -and $adminUid -gt 0) {
        Write-TestLog "Bat dau don dep du lieu kiem thu A4.8 de bao toan so lieu doi soat 6 thang..."
        if ($createdOrderIds.Count -gt 0) {
            $orderIdArr = @($createdOrderIds | Select-Object -Unique)
            $null = Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'sale.order' -Method 'unlink' -PosArgs (,$orderIdArr)
            Write-TestLog ("Da xoa sale.order test IDs: " + ($orderIdArr -join ', '))
        }
        if ($createdLeadIds.Count -gt 0) {
            $leadIdArr = @($createdLeadIds | Select-Object -Unique)
            $null = Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'crm.lead' -Method 'unlink' -PosArgs (,$leadIdArr)
            Write-TestLog ("Da xoa crm.lead test IDs: " + ($leadIdArr -join ', '))
        }
        $leftoverPartners = @(Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'res.partner' -Method 'search_read' `
            -PosArgs (,@(,@('email', '=', 'woo.order.a48@example.invalid'))) -KwArgs @{ fields = @('id') })
        foreach ($lp in $leftoverPartners) { $createdPartnerIds.Add([int]$lp.id) }
        if ($createdPartnerIds.Count -gt 0) {
            $partnerIdArr = @($createdPartnerIds | Select-Object -Unique)
            Remove-OdooPartners -AdminId $adminUid -AdminPass $adminPassword -PartnerIds $partnerIdArr
            Write-TestLog ("Da xoa res.partner test IDs: " + ($partnerIdArr -join ', '))
        }
    }
}

if (-not $SkipCleanup) {
    # 5. Doi soat toan ven co so du lieu 6 thang
    $customerCount = [int](Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'res.partner' -Method 'search_count' `
        -PosArgs (,@(,@('customer_rank', '>', 0))))
    $baseLeadCount = [int](Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'crm.lead' -Method 'search_count' `
        -PosArgs (,@(,@('name', 'not ilike', 'A47-GROUP-'))) `
        -KwArgs @{ context = @{ active_test = $false } })
    $wpLeadLeftover = [int](Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'crm.lead' -Method 'search_count' `
        -PosArgs (,@(,@('name', 'ilike', '[WP-LEAD]'))) `
        -KwArgs @{ context = @{ active_test = $false } })
    $orderCount = [int](Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'sale.order' -Method 'search_count' `
        -PosArgs (,@()))
    $wooOrderLeftover = [int](Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'sale.order' -Method 'search_count' `
        -PosArgs (,@(,@('origin', 'ilike', '[WOO-ORDER]'))))
    $confirmedOrders = @(Invoke-OdooModel -Uid $adminUid -Password $adminPassword -Model 'sale.order' -Method 'search_read' `
        -PosArgs (,@(,@('state', 'in', @('sale', 'done')))) `
        -KwArgs @{ fields = @('amount_total') })
    $confirmedRevenue = [double](($confirmedOrders | Measure-Object -Property amount_total -Sum).Sum)

    $reconciliation = [ordered]@{
        customers_count   = $customerCount
        base_leads_count  = $baseLeadCount
        wp_leads_leftover = $wpLeadLeftover
        orders_count      = $orderCount
        woo_leftover      = $wooOrderLeftover
        confirmed_revenue = $confirmedRevenue
    }

    Add-Assertion 'Doi soat DB sau don dep: 40 khach hang, 25 lead goc, 72 don hang, doanh thu 58.765.000 VND' `
        ($customerCount -eq 40 -and $baseLeadCount -eq 25 -and $wpLeadLeftover -eq 0 -and $orderCount -eq 72 -and $wooOrderLeftover -eq 0 -and [math]::Abs($confirmedRevenue - 58765000.0) -lt 0.01) `
        ("KH=$customerCount | Lead=$baseLeadCount (WP ton=$wpLeadLeftover) | Don=$orderCount (WOO ton=$wooOrderLeftover) | DoanhThu=$confirmedRevenue")
}

$summaryObj = [ordered]@{
    criterion         = 'A4.8 - Buoc 1 (WordPress Lead Form & WooCommerce -> Odoo 18 Bridge)'
    checked_at        = ([DateTime]::Now.ToString('o'))
    passed            = $true
    bridge_url        = $BridgeBaseUrl
    wordpress_url     = $WordPressUrl
    odoo_db           = $odooDb
    odoo_api_login    = $apiLogin
    odoo_api_uid      = $apiUid
    woo_ping_test     = $wooPingResponse
    wp_lead_json_test = $leadJsonResponse
    wp_lead_form_test = $leadFormResponse
    woo_order_test    = $wooOrderResponse
    cleaned_up        = (-not [bool]$SkipCleanup)
    reconciliation    = $reconciliation
    checks            = $checks.ToArray()
}

[IO.File]::WriteAllText($resultJsonPath, (ConvertTo-Json -InputObject $summaryObj -Depth 20), $utf8NoBom)
[IO.File]::WriteAllLines($testLogPath, $logLines.ToArray(), $utf8NoBom)
Write-TestLog "HOAN TAT: Ket qua luu tai $resultJsonPath va $testLogPath"
