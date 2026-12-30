# HSA API Live Verification & Full JSON Log

- **Target**: `https://api.hsa.edu.vn` (Frontend: `https://id.hsa.edu.vn`, Viện Quản lý chất lượng và Khảo thí — ĐHQGHN)
- **Verified at**: `2026-12-30 15:49:41 UTC`
- **Scope**: Safe read-only `GET` requests only (không gọi các endpoint `POST`/`PUT`/`PATCH`/`DELETE` làm thay đổi dữ liệu). Các endpoint yêu cầu xác thực (`401`/`403`) được gắn nhãn **`Need login`**.

## 1. Bảng tổng hợp các `GET` Endpoint đã fetch trực tiếp

| # | Endpoint | HTTP | Trạng thái | Size | Cache-Control |
|---|---|---:|---|---:|---|
| 1 | `GET /v1/config` | `200` | Public OK | `2691 B` | `public, s-maxage=30` |
| 2 | `GET /v1/exam/periods` | `200` | Public OK | `558 B` | `public, s-maxage=30` |
| 3 | `GET /v1/exam/batches/01a2b02e-0c18-7172-8c8a-7b959ad5bed1/availability` | `200` | Public OK | `8229 B` | `public, s-maxage=30` |
| 4 | `GET /v1/profile/schema` | `200` | Public OK | `2650 B` | `public, max-age=0, s-maxage=3600` |
| 5 | `GET /v1/content/banners` | `200` | Public OK | `12 B` | `public, max-age=0, s-maxage=300` |
| 6 | `GET /v1/content/categories` | `200` | Public OK | `178 B` | `public, max-age=0, s-maxage=300` |
| 7 | `GET /v1/content/posts` | `200` | Public OK | `60 B` | `public, max-age=0, s-maxage=300` |
| 8 | `GET /v1/directory/provinces` | `200` | Public OK | `1245 B` | `public, max-age=0, s-maxage=3600` |
| 9 | `GET /v1/directory/colleges` | `200` | Public OK | `33266 B` | `public, max-age=0, s-maxage=3600` |
| 10 | `GET /v1/directory/schools?provinceCode=0001` | `200` | Public OK | `15140 B` | `public, max-age=0, s-maxage=3600` |
| 11 | `GET /v1/auth/waiting-room/ticket` | `404` | 404 Not Found | `251 B` | `private, no-store` |
| 12 | `GET /v1/directory/provinces/0001/wards` | `200` | Public OK | `10416 B` | `public, max-age=0, s-maxage=3600` |
| 13 | `GET /v1/me/bootstrap` | `401` | **Need login** | `199 B` | `private, no-store` |
| 14 | `GET /v1/me/profile` | `401` | **Need login** | `197 B` | `private, no-store` |
| 15 | `GET /v1/me/profile/education` | `401` | **Need login** | `207 B` | `private, no-store` |
| 16 | `GET /v1/me/profile/aspirations` | `401` | **Need login** | `209 B` | `private, no-store` |
| 17 | `GET /v1/me/profile/transcript` | `401` | **Need login** | `208 B` | `private, no-store` |
| 18 | `GET /v1/me/documents` | `401` | **Need login** | `199 B` | `private, no-store` |
| 19 | `GET /v1/me/inbox` | `401` | **Need login** | `195 B` | `private, no-store` |
| 20 | `GET /v1/exam/registrations/me` | `401` | **Need login** | `208 B` | `private, no-store` |
| 21 | `GET /v1/exam/results/me` | `401` | **Need login** | `202 B` | `private, no-store` |
| 22 | `GET /v1/payment/methods` | `401` | **Need login** | `202 B` | `private, no-store` |
| 23 | `GET /v1/payment/receipts/me` | `401` | **Need login** | `206 B` | `private, no-store` |
| 24 | `GET /v1/invoice/invoices/me` | `401` | **Need login** | `206 B` | `private, no-store` |
| 25 | `GET /exam/views/registration/available-period` | `404` | 404 Not Found | `223 B` | `private, no-store` |
| 26 | `GET /exam/views/registration/available-batch` | `404` | 404 Not Found | `222 B` | `private, no-store` |
| 27 | `GET /exam/views/registration/available-location` | `404` | 404 Not Found | `225 B` | `private, no-store` |
| 28 | `GET /exam/views/registration/available-slot` | `404` | 404 Not Found | `221 B` | `private, no-store` |

## 2. Danh sách các Mutation Endpoint (`POST`/`PUT`/`PATCH`/`DELETE`) tìm thấy trong Frontend Bundle

> Không gọi trực tiếp để tránh tác động lên server thật; trích xuất nguyên văn từ bundle `index.js` của `id.hsa.edu.vn`.

| Method | Endpoint | Trạng thái | Ghi chú |
|---|---|---|---|
| `POST` | `/v1/auth/login` | Public (Entry) | Body `{identifier, password}`; trả HttpOnly session cookie + `hsa_csrf` cookie. Có thể yêu cầu `X-Recaptcha-Token` + `X-Recaptcha-Version`, `X-Waiting-Room-Ticket` |
| `POST` | `/v1/auth/refresh` | **Need login** | Refresh phiên bằng cookie + header `X-CSRF-Token` |
| `POST` | `/v1/auth/logout` | **Need login** | Đăng xuất, yêu cầu `X-CSRF-Token` |
| `POST` | `/v1/auth/signup` | Public (Entry) | Yêu cầu `Idempotency-Key`, `X-Recaptcha-Token`, `X-Waiting-Room-Ticket` (hiện `signUp.enabled: false`) |
| `POST` | `/v1/auth/verify` | Public (Entry) | Xác thực tài khoản |
| `POST` | `/v1/auth/verify/resend` | Public (Entry) | Body `{verificationId}` |
| `POST` | `/v1/auth/password/forgot` | Public (Entry) | Quên mật khẩu |
| `POST` | `/v1/auth/password/reset` | Public (Entry) | Đặt lại mật khẩu |
| `POST` | `/v1/auth/password/set-by-link` | Public (Entry) | Đặt mật khẩu qua link |
| `POST` | `/v1/auth/password/change` | **Need login** | Đổi mật khẩu |
| `POST` | `/v1/auth/step-up` | **Need login** | Xác thực bổ sung cho hành động nhạy cảm |
| `POST` | `/v1/auth/waiting-room/tickets` | Public (Entry) | Xin vé hàng chờ `{gate, identifier}` |
| `DELETE` | `/v1/auth/waiting-room/ticket` | Public (Ticket) | Thoát hàng chờ (`X-Waiting-Room-Ticket`) |
| `POST` | `/v1/exam/registrations` | **Need login** | Đăng ký ca thi `{slotId}` + `Idempotency-Key` + `X-CSRF-Token` |
| `POST` | `/v1/exam/registrations/{id}/cancellation` | **Need login** | Hủy đăng ký ca thi `{reason}` |
| `POST` | `/v1/payment/receipts` | **Need login** | Tạo biên lai thanh toán (`Idempotency-Key`) |
| `POST` | `/v1/payment/receipts/{id}/cancel` | **Need login** | Hủy biên lai thanh toán |
| `GET` | `/v1/payment/registrations/{id}/session` | **Need login** | Lấy phiên thanh toán theo `registrationId` |
| `GET` | `/v1/invoice/invoices/{id}/file` | **Need login** | Tải hóa đơn theo `invoiceId` |
| `GET` | `/v1/media/exam-results/{id}/score-report.pdf` | **Need login** | Tải phiếu báo điểm PDF |
| `PATCH` | `/v1/me/profile` | **Need login** | Cập nhật hồ sơ cá nhân |
| `POST` | `/v1/me/profile/citizen-cert-check` | **Need login** | Kiểm tra CCCD `{citizenCertId}` |
| `PATCH` | `/v1/me/profile/education` | **Need login** | Cập nhật học vấn |
| `PUT` | `/v1/me/profile/aspirations` | **Need login** | Cập nhật nguyện vọng |
| `PATCH` | `/v1/me/profile/transcript` | **Need login** | Cập nhật học bạ |
| `POST` | `/v1/me/profile/phone-verification/send` | **Need login** | Gửi mã xác thực SĐT `{method}` |
| `POST` | `/v1/me/profile/phone-verification/confirm` | **Need login** | Xác nhận mã SĐT `{code}` |
| `POST` | `/v1/media/files` | **Need login** | Upload file (ảnh chân dung / CCCD) |
| `PUT` | `/v1/me/documents/portrait` | **Need login** | Gắn ảnh chân dung `{mediaId, consentVersion}` |
| `PUT` | `/v1/me/documents/citizen-cert` | **Need login** | Gắn ảnh CCCD |
| `POST` | `/v1/me/documents/citizen-cert/failed-pairs` | **Need login** | Ghi nhận cặp ảnh CCCD lỗi |
| `POST` | `/v1/me/documents/citizen-cert/scan-request` | **Need login** | Yêu cầu quét lại CCCD `{failedPairId}` |
| `POST` | `/v1/me/documents/face-review-request` | **Need login** | Yêu cầu duyệt ảnh khuôn mặt thủ công |
| `POST` | `/v1/me/inbox/{id}/read` | **Need login** | Đánh dấu đã đọc 1 thông báo |
| `POST` | `/v1/me/inbox/read-all` | **Need login** | Đánh dấu đã đọc tất cả `{before}` |
| `POST` | `/accounts/sign-in` | Deprecated (`404`) | Endpoint cũ đã bị xóa trên `api.hsa.edu.vn` |

---

## 3. Full JSON Log từng `GET` Endpoint

### 1. `GET /v1/config` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/config`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `73.7 ms` | **Size**: `2691 bytes`
- **Cache-Control**: `public, s-maxage=30`

```json
{
  "signIn": {
    "enabled": true
  },
  "signUp": {
    "enabled": false,
    "allowedEmailDomains": [
      "gmail.com",
      "yahoo.com",
      "yahoo.com.vn",
      "ymail.com",
      "outlook.com",
      "outlook.com.vn",
      "hotmail.com",
      "live.com",
      "msn.com",
      "icloud.com",
      "me.com",
      "mac.com"
    ]
  },
  "googleLogin": {
    "enabled": false
  },
  "recaptcha": {
    "enabled": false
  },
  "waitingRoom": {
    "gates": {
      "auth.login": {
        "enabled": false
      },
      "auth.signup": {
        "enabled": false
      }
    },
    "defaultPollMs": 5000
  },
  "features": {
    "app.auth.sign-in.enabled": true,
    "app.auth.sign-up.enabled": false,
    "app.waiting-room.auth.login.enabled": false,
    "app.waiting-room.auth.signup.enabled": false,
    "app.waiting-room.poll.default-ms": 5000,
    "identity.documents.complaint-contact": {
      "email": "khaothi@vnu.edu.vn",
      "hotline": "1900866891",
      "message": "Nếu cần hỗ trợ về hồ sơ, vui lòng liên hệ hotline hoặc email của Kỳ thi Đánh giá năng lực."
    },
    "identity.documents.failed-pairs.max-image-bytes": 1048576,
    "identity.documents.photo-fetch.enabled": true,
    "identity.documents.scan-failure-threshold": 3,
    "identity.profile.locked-fields": [
      "fullName",
      "dateOfBirth",
      "gender",
      "citizenCertId",
      "portraitPhoto",
      "citizenCertPhotos"
    ]
  },
  "documents": {
    "photoFetchEnabled": true,
    "scanFailureThreshold": 3,
    "consent": {
      "version": 2,
      "body": "Tôi đồng ý để Viện Quản lý chất lượng và Khảo thí, Đại học Quốc gia Hà Nội thu thập, lưu trữ và xử lý ảnh chân dung, ảnh hai mặt căn cước công dân/thẻ căn cước và thông tin đọc được từ các ảnh này, nhằm xác minh danh tính người dự thi và tổ chức Kỳ thi Đánh giá năng lực, gồm cả việc in ảnh chân dung trên phiếu báo điểm.\n\nPhần mềm tự động so khuôn mặt trên ảnh chân dung với ảnh trên căn cước. Khi phần mềm chưa kết luận được, cán bộ được giao nhiệm vụ có thể xem ảnh để kiểm tra.\n\nTôi có thể đề nghị xem, sửa, xoá các dữ liệu này hoặc rút lại sự đồng ý qua hotline 1900866891 hoặc email khaothi@vnu.edu.vn. Tôi hiểu rằng nếu thiếu các ảnh này, tôi không thể đăng ký dự thi."
    },
    "complaint": {
      "email": "khaothi@vnu.edu.vn",
      "hotline": "1900866891",
      "message": "Nếu cần hỗ trợ về hồ sơ, vui lòng liên hệ hotline hoặc email của Kỳ thi Đánh giá năng lực."
    },
    "limits": {
      "maxBytes": 3145728,
      "maxPixels": 25000000,
      "certMinLongSide": 0,
      "failedPairMaxBytes": 1048576,
      "portrait": {
        "minWidth": 600,
        "minHeight": 800,
        "maxBytes": 1048576,
        "aspect": "3:4"
      }
    }
  },
  "profileLock": {
    "lockedFields": [
      "fullName",
      "dateOfBirth",
      "gender",
      "citizenCertId",
      "portraitPhoto",
      "citizenCertPhotos"
    ]
  },
  "phoneVerification": {
    "enabled": true,
    "requiredForRegistration": true
  },
  "loginRestriction": null
}
```

### 2. `GET /v1/exam/periods` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/exam/periods`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `21.8 ms` | **Size**: `558 bytes`
- **Cache-Control**: `public, s-maxage=30`

```json
{
  "items": [
    {
      "id": "01a2b014-d98a-7dd2-92c5-e27f4ced0f61",
      "code": "TES2027",
      "name": "Test 2027 - Không thanh toán",
      "year": 2027,
      "status": "OPEN",
      "examFee": 5200,
      "maxRegistrationsPerAccount": 2,
      "minDaysBetweenExams": 28,
      "paymentTtlMinutes": 5760,
      "batches": [
        {
          "id": "01a2b02e-0c18-7172-8c8a-7b959ad5bed1",
          "code": "701",
          "name": "HSA701",
          "status": "OPEN",
          "registerOpenAt": "2026-12-22T01:00:00Z",
          "registerCloseAt": "2027-01-30T10:00:00Z",
          "startDate": "2027-03-13",
          "endDate": "2027-03-14",
          "autoOpenClose": false,
          "listClosedAt": null
        }
      ]
    }
  ],
  "serverTime": "2026-12-30T15:49:34.947700797Z"
}
```

### 3. `GET /v1/exam/batches/01a2b02e-0c18-7172-8c8a-7b959ad5bed1/availability` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/exam/batches/01a2b02e-0c18-7172-8c8a-7b959ad5bed1/availability`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `41.3 ms` | **Size**: `8229 bytes`
- **Cache-Control**: `public, s-maxage=30`

```json
{
  "batchId": "01a2b02e-0c18-7172-8c8a-7b959ad5bed1",
  "showSeatCounts": false,
  "locations": [
    {
      "id": "01a2b02e-0c18-7282-8a66-c171283d26b9",
      "name": "Trường ĐH Công nghệ Kỹ thuật Ninh Bình",
      "addressLine": "Tầng 1-5, Tòa nhà A4 & A5, Trường Đại học Công nghệ Kỹ thuật Ninh Bình. Số 172 đường Phù Nghĩa, Ninh Bình",
      "provinceCode": "0006",
      "slots": [
        {
          "id": "01a2b02e-0c18-7979-9901-9ed58eed54e4",
          "code": "701-SKN-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7283-ae6e-88453918cb74",
          "code": "701-SKN-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-78bc-b9bf-0e69b3fe17de",
          "code": "701-SKN-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7782-82a5-beec33390af7",
          "code": "701-SKN-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7224-81f0-2c5e62afa807",
      "name": "Trường Đại học Hoa Lư (Ninh Bình)",
      "addressLine": "Tòa nhà T, Trường Đại học Hoa Lư. 336 Xuân Thành, phường Hoa Lư, Ninh Bình.",
      "provinceCode": "0006",
      "slots": [
        {
          "id": "01a2b02e-0c18-70ec-873f-e34046da84a7",
          "code": "701-DNB-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-73c8-95f8-04221bdd2856",
          "code": "701-DNB-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7892-b268-6cf06a9fc3e9",
          "code": "701-DNB-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7b3d-a293-faf1733fff8b",
          "code": "701-DNB-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7e1c-8206-70ae9c15c872",
      "name": "Trường Đại học Lao động - Xã hội",
      "addressLine": "Số 43 đường Trần Duy Hưng, phường Yên Hòa, Hà Nội.",
      "provinceCode": "0001",
      "slots": [
        {
          "id": "01a2b02e-0c18-7bb7-adf1-9488e6b88e7c",
          "code": "701-DLX-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7f8f-81ce-788ce285e0dd",
          "code": "701-DLX-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7e5c-ba48-24f7cece6393",
          "code": "701-DLX-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7551-a35f-0d6276ec857b",
          "code": "701-DLX-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7a3a-98bb-989758875343",
      "name": "Trường Đại học Thái Bình (Hưng Yên)",
      "addressLine": "Tầng 3, Tòa nhà F, Trường ĐH Thái Bình, Phường Thái Bình, Hưng Yên.",
      "provinceCode": "0005",
      "slots": [
        {
          "id": "01a2b02e-0c18-7b64-8ca5-3e4e835f32bf",
          "code": "701-DTB-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7076-8412-1e0206393d07",
          "code": "701-DTB-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7932-a369-fbccb06cea73",
          "code": "701-DTB-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7088-86a3-b7739e331f0e",
          "code": "701-DTB-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7fb2-8bd7-e3fdda6a1025",
      "name": "Trường Đại học Thăng Long",
      "addressLine": "Tầng 7, Nhà A-B, Trường Đại học Thăng Long. Đường Nghiêm Xuân Yêm, Phường Định Công, Hà Nội.",
      "provinceCode": "0001",
      "slots": [
        {
          "id": "01a2b02e-0c18-74b7-b6f6-7a33c32fdc35",
          "code": "701-DTL-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7ca2-b1e9-a340201d67be",
          "code": "701-DTL-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7a12-aded-b72a0b58a54f",
          "code": "701-DTL-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-74ed-a7ba-00f3d7946e45",
          "code": "701-DTL-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7d4f-bb6e-2b5c574c7b94",
      "name": "Trường Đại học Tài nguyên và Môi trường Hà Nội",
      "addressLine": "Tầng 7-9, Tòa nhà A, Trường Đại học Tài Nguyên và Môi trường Hà Nội. Số 41A đường Phú Diễn, P. Phú Diễn, Hà Nội.",
      "provinceCode": "0001",
      "slots": [
        {
          "id": "01a2b02e-0c18-79f2-a7d7-f0022a7fe97e",
          "code": "701-DMT-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7960-80a3-4a16e07c269f",
          "code": "701-DMT-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7a4f-947b-dcfd36fc6da3",
          "code": "701-DMT-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7845-a63e-85177aa28f4e",
          "code": "701-DMT-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-70c7-b89c-49e202f22e8f",
      "name": "Trường Đại học Đại Nam",
      "addressLine": "Tòa nhà GĐ1, GĐ2, Trường Đại học Đại Nam. Số 1, Phố Xốm, Phường Phú Lương, Hà Nội.",
      "provinceCode": "0001",
      "slots": [
        {
          "id": "01a2b02e-0c18-7531-9bfc-38d16f099d9a",
          "code": "701-DDN-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7c7a-a26f-22c8af8b7a1d",
          "code": "701-DDN-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7c06-8443-3d794a9e08f0",
          "code": "701-DDN-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7c35-a78e-02c61a074995",
          "code": "701-DDN-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    },
    {
      "id": "01a2b02e-0c18-7e8f-a08b-1b15b9ba8b97",
      "name": "Viện Quản lý Chất lượng và Khảo thí - Cầu Giấy",
      "addressLine": "Tầng 3, Nhà C1T. Số 144 Xuân Thủy, phường Cầu Giấy, Hà Nội.",
      "provinceCode": "0001",
      "slots": [
        {
          "id": "01a2b02e-0c18-761f-a997-037c2261c385",
          "code": "701-TKT-13S",
          "name": "Ca sáng - Thứ Bảy",
          "eventAt": "2027-03-13T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7090-ba13-de44d4a3688b",
          "code": "701-TKT-13C",
          "name": "Ca chiều - Thứ Bảy",
          "eventAt": "2027-03-13T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7029-ba2c-8f5fc765fed1",
          "code": "701-TKT-14S",
          "name": "Ca sáng - Chủ nhật",
          "eventAt": "2027-03-14T00:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        },
        {
          "id": "01a2b02e-0c18-7a0b-b7bf-1beb3e11715d",
          "code": "701-TKT-14C",
          "name": "Ca chiều - Chủ nhật",
          "eventAt": "2027-03-14T06:00:00Z",
          "hasSeats": true,
          "status": "OPEN",
          "displayStatus": "OPEN"
        }
      ]
    }
  ],
  "serverTime": "2026-12-30T15:49:35.242623192Z"
}
```

### 4. `GET /v1/profile/schema` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/profile/schema`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `17.7 ms` | **Size**: `2650 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=3600`

```json
{
  "schemaVersion": 1,
  "sections": [
    {
      "section": "PERSONAL",
      "schemaVersion": 1,
      "label": "Thông tin cá nhân",
      "stepOrder": 1,
      "save": {
        "method": "PATCH",
        "path": "/v1/me/profile"
      },
      "requiredFields": [
        {
          "path": "fullName",
          "label": "Họ và tên"
        },
        {
          "path": "dateOfBirth",
          "label": "Ngày sinh"
        },
        {
          "path": "gender",
          "label": "Giới tính"
        },
        {
          "path": "citizenCertId",
          "label": "Số CCCD/CMND"
        }
      ],
      "optionalFields": [
        "birthPlaceProvinceCode",
        "birthPlaceOther"
      ]
    },
    {
      "section": "CONTACT",
      "schemaVersion": 1,
      "label": "Liên hệ và địa chỉ",
      "stepOrder": 2,
      "save": {
        "method": "PATCH",
        "path": "/v1/me/profile"
      },
      "requiredFields": [
        {
          "path": "contactPhone",
          "label": "Số điện thoại liên hệ"
        },
        {
          "path": "permanentProvinceCode",
          "label": "Tỉnh/Thành phố thường trú"
        },
        {
          "path": "permanentWardCode",
          "label": "Phường/Xã thường trú"
        }
      ],
      "optionalFields": [
        "contactEmail",
        "permanentAddressLine"
      ]
    },
    {
      "section": "EDUCATION",
      "schemaVersion": 1,
      "label": "Học vấn",
      "stepOrder": 3,
      "save": {
        "method": "PATCH",
        "path": "/v1/me/profile/education"
      },
      "requiredFields": [
        {
          "path": "priorityArea",
          "label": "Khu vực ưu tiên"
        },
        {
          "path": "graduationYear",
          "label": "Năm tốt nghiệp"
        },
        {
          "anyOf": [
            "schools.10.schoolCode",
            "schools.10.schoolNameOther"
          ],
          "label": "Trường THPT lớp 10"
        },
        {
          "path": "schools.10.provinceCode",
          "label": "Tỉnh/Thành phố trường lớp 10"
        },
        {
          "anyOf": [
            "schools.11.schoolCode",
            "schools.11.schoolNameOther"
          ],
          "label": "Trường THPT lớp 11"
        },
        {
          "path": "schools.11.provinceCode",
          "label": "Tỉnh/Thành phố trường lớp 11"
        },
        {
          "anyOf": [
            "schools.12.schoolCode",
            "schools.12.schoolNameOther"
          ],
          "label": "Trường THPT lớp 12"
        },
        {
          "path": "schools.12.provinceCode",
          "label": "Tỉnh/Thành phố trường lớp 12"
        }
      ],
      "optionalFields": []
    },
    {
      "section": "TRANSCRIPT",
      "schemaVersion": 1,
      "label": "Học bạ",
      "stepOrder": 4,
      "save": {
        "method": "PATCH",
        "path": "/v1/me/profile/transcript"
      },
      "requiredFields": [],
      "optionalFields": [],
      "transcript": {
        "grades": [
          10,
          11,
          12
        ],
        "requiredGrades": [
          10,
          11
        ],
        "semesters": [
          1,
          2
        ],
        "subjects": [
          {
            "code": "MATH",
            "label": "Toán"
          },
          {
            "code": "LITERATURE",
            "label": "Văn"
          },
          {
            "code": "ENGLISH",
            "label": "Anh"
          },
          {
            "code": "PHYSICS",
            "label": "Lý"
          },
          {
            "code": "CHEMISTRY",
            "label": "Hóa"
          },
          {
            "code": "BIOLOGY",
            "label": "Sinh"
          },
          {
            "code": "HISTORY",
            "label": "Sử"
          },
          {
            "code": "GEOGRAPHY",
            "label": "Địa"
          }
        ],
        "score": {
          "min": 0,
          "max": 10,
          "decimals": 2
        },
        "note": "Thí sinh nhập số 0 với các môn không học."
      }
    }
  ],
  "enums": {
    "gender": [
      {
        "value": "MALE",
        "label": "Nam"
      },
      {
        "value": "FEMALE",
        "label": "Nữ"
      },
      {
        "value": "OTHER",
        "label": "Khác"
      }
    ],
    "priorityArea": [
      {
        "value": "KV1",
        "label": "Khu vực 1"
      },
      {
        "value": "KV2",
        "label": "Khu vực 2"
      },
      {
        "value": "KV2_NT",
        "label": "Khu vực 2 - Nông thôn"
      },
      {
        "value": "KV3",
        "label": "Khu vực 3"
      }
    ]
  }
}
```

### 5. `GET /v1/content/banners` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/content/banners`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `y1` | **Latency**: `18.3 ms` | **Size**: `12 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=300`

```json
{
  "items": []
}
```

### 6. `GET /v1/content/categories` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/content/categories`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `y1` | **Latency**: `17.4 ms` | **Size**: `178 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=300`

```json
{
  "items": [
    {
      "slug": "thong-bao",
      "name": "Thông báo"
    },
    {
      "slug": "huong-dan",
      "name": "Hướng dẫn"
    },
    {
      "slug": "lich-thi",
      "name": "Lịch thi"
    },
    {
      "slug": "ket-qua",
      "name": "Kết quả"
    }
  ]
}
```

### 7. `GET /v1/content/posts` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/content/posts`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `y1` | **Latency**: `14.9 ms` | **Size**: `60 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=300`

```json
{
  "items": [],
  "page": 1,
  "pageSize": 20,
  "total": 0,
  "totalPages": 0
}
```

### 8. `GET /v1/directory/provinces` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/directory/provinces`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `11.9 ms` | **Size**: `1245 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=3600`

```json
{
  "items": [
    {
      "code": "0001",
      "name": "Hà Nội"
    },
    {
      "code": "0007",
      "name": "Cao Bằng"
    },
    {
      "code": "0008",
      "name": "Tuyên Quang"
    },
    {
      "code": "0009",
      "name": "Lào Cai"
    },
    {
      "code": "0013",
      "name": "Điện Biên"
    },
    {
      "code": "0014",
      "name": "Lai Châu"
    },
    {
      "code": "0015",
      "name": "Sơn La"
    },
    {
      "code": "0010",
      "name": "Thái Nguyên"
    },
    {
      "code": "0011",
      "name": "Lạng Sơn"
    },
    {
      "code": "0003",
      "name": "Quảng Ninh"
    },
    {
      "code": "0012",
      "name": "Phú Thọ"
    },
    {
      "code": "0002",
      "name": "Bắc Ninh"
    },
    {
      "code": "0004",
      "name": "Hải Phòng"
    },
    {
      "code": "0005",
      "name": "Hưng Yên"
    },
    {
      "code": "0006",
      "name": "Ninh Bình"
    },
    {
      "code": "0016",
      "name": "Thanh Hóa"
    },
    {
      "code": "0017",
      "name": "Nghệ An"
    },
    {
      "code": "0018",
      "name": "Hà Tĩnh"
    },
    {
      "code": "0019",
      "name": "Quảng Trị"
    },
    {
      "code": "0020",
      "name": "Huế"
    },
    {
      "code": "0021",
      "name": "Đà Nẵng"
    },
    {
      "code": "0022",
      "name": "Quảng Ngãi"
    },
    {
      "code": "0023",
      "name": "Khánh Hòa"
    },
    {
      "code": "0024",
      "name": "Gia Lai"
    },
    {
      "code": "0025",
      "name": "Đắk Lắk"
    },
    {
      "code": "0026",
      "name": "Lâm Đồng"
    },
    {
      "code": "0027",
      "name": "Tây Ninh"
    },
    {
      "code": "0028",
      "name": "Đồng Nai"
    },
    {
      "code": "0029",
      "name": "Hồ Chí Minh"
    },
    {
      "code": "0030",
      "name": "Vĩnh Long"
    },
    {
      "code": "0031",
      "name": "Đồng Tháp"
    },
    {
      "code": "0032",
      "name": "An Giang"
    },
    {
      "code": "0033",
      "name": "Cần Thơ"
    },
    {
      "code": "0034",
      "name": "Cà Mau"
    }
  ]
}
```

### 9. `GET /v1/directory/colleges` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/directory/colleges`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `73.0 ms` | **Size**: `33266 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=3600`

```json
{
  "items": [
    {
      "code": "AD1",
      "name": "Cao Đẳng An Ninh Nhân Dân 1"
    },
    {
      "code": "AD2",
      "name": "Cao Đẳng An Ninh Nhân Dân 2"
    },
    {
      "code": "CSA",
      "name": "Cao Đẳng Asean"
    },
    {
      "code": "CKB",
      "name": "Cao Đẳng Bách Khoa Đà Nẵng"
    },
    {
      "code": "CBK",
      "name": "Cao Đẳng Bách Khoa Hưng Yên"
    },
    {
      "code": "CBV",
      "name": "Cao Đẳng Bách Việt"
    },
    {
      "code": "CBC",
      "name": "Cao Đẳng Bán Công Công Nghệ và Quản Trị Doanh Nghiệp"
    },
    {
      "code": "C56",
      "name": "Cao Đẳng Bến Tre"
    },
    {
      "code": "C37",
      "name": "Cao Đẳng Bình Định"
    },
    {
      "code": "C55",
      "name": "Cao Đẳng Cần Thơ"
    },
    {
      "code": "CD1",
      "name": "Cao Đẳng Cảnh Sát Nhân Dân 1"
    },
    {
      "code": "CD2",
      "name": "Cao đẳng Cảnh sát Nhân dân II"
    },
    {
      "code": "CEN",
      "name": "Cao Đẳng Cơ Điện Và Nông Nghiệp Nam Bộ"
    },
    {
      "code": "CKL",
      "name": "Cao Đẳng Cơ Khí Luyện Kim"
    },
    {
      "code": "C11",
      "name": "Cao Đẳng Cộng Đồng Bắc Kạn"
    },
    {
      "code": "C47",
      "name": "Cao Đẳng Cộng Đồng Bình Thuận"
    },
    {
      "code": "D61",
      "name": "Cao Đẳng Cộng Đồng Cà Mau"
    },
    {
      "code": "D50",
      "name": "Cao Đẳng Cộng Đồng Đồng Tháp"
    },
    {
      "code": "CHN",
      "name": "Cao Đẳng Cộng Đồng Hà Nội"
    },
    {
      "code": "D20",
      "name": "Cao Đẳng Cộng Đồng Hà Tây"
    },
    {
      "code": "D03",
      "name": "Cao Đẳng Cộng Đồng Hải Phòng"
    },
    {
      "code": "D64",
      "name": "Cao Đẳng Cộng Đồng Hậu Giang"
    },
    {
      "code": "D54",
      "name": "Cao Đẳng Cộng Đồng Kiên Giang"
    },
    {
      "code": "CLC",
      "name": "Cao Đẳng Cộng Đồng Lai Châu"
    },
    {
      "code": "CLA",
      "name": "Cao Đẳng Cộng Đồng Lào Cai"
    },
    {
      "code": "CST",
      "name": "Cao Đẳng Cộng Đồng Sóc Trăng"
    },
    {
      "code": "D57",
      "name": "Cao Đẳng Cộng Đồng Vĩnh Long"
    },
    {
      "code": "CDQ",
      "name": "Cao Đẳng Công Kỹ Nghệ Đông Á"
    },
    {
      "code": "CNH",
      "name": "Cao Đẳng Công Nghệ Hà Nội"
    },
    {
      "code": "CEM",
      "name": "Cao Đẳng Công Nghệ Kinh Tế Và Thủy Lợi Miền Trung"
    },
    {
      "code": "CHV",
      "name": "Cao Đẳng Công Nghệ Thông Tin Hữu Nghị Việt Hàn"
    },
    {
      "code": "CDC",
      "name": "Cao đẳng Công Nghệ Thông Tin TPHCM"
    },
    {
      "code": "CCO",
      "name": "Cao Đẳng Công Nghệ Thủ Đức"
    },
    {
      "code": "CCZ",
      "name": "Cao Đẳng Công Nghệ và Kinh Doanh Việt Tiến"
    },
    {
      "code": "CBL",
      "name": "Cao Đẳng Công Nghệ Và Kinh Tế Bảo Lộc"
    },
    {
      "code": "CXD",
      "name": "Cao Đẳng Công Nghệ và Kinh Tế Công Nghiệp"
    },
    {
      "code": "CHK",
      "name": "Cao Đẳng Công Nghệ Và Kinh Tế Hà Nội"
    },
    {
      "code": "COT",
      "name": "Cao Đẳng Công Nghệ Và Kỹ Thuật Ô Tô"
    },
    {
      "code": "CMT",
      "name": "Cao Đẳng Công Nghệ Và Môi Trường"
    },
    {
      "code": "CDS",
      "name": "Cao Đẳng Công Nghệ và Quản Trị Sonadezi"
    },
    {
      "code": "CBT",
      "name": "Cao Đẳng Công Nghệ và Thương Mại Hà Nội"
    },
    {
      "code": "CVT",
      "name": "Cao Đẳng Công Nghệ Viettronics"
    },
    {
      "code": "CCC",
      "name": "Cao Đẳng Công Nghiệp Cẩm Phả"
    },
    {
      "code": "CSC",
      "name": "Cao Đẳng Công Nghiệp Cao Su"
    },
    {
      "code": "CCA",
      "name": "Cao Đẳng Công Nghiệp Hóa Chất"
    },
    {
      "code": "CCH",
      "name": "Cao Đẳng Công Nghiệp Huế"
    },
    {
      "code": "CCY",
      "name": "Cao Đẳng Công Nghiệp Hưng Yên"
    },
    {
      "code": "CCI",
      "name": "Cao Đẳng Công Nghiệp In"
    },
    {
      "code": "CND",
      "name": "Cao Đẳng Công Nghiệp Nam Định"
    },
    {
      "code": "CPY",
      "name": "Cao Đẳng Công Nghiệp Phúc Yên"
    },
    {
      "code": "QPH",
      "name": "Cao Đẳng Công Nghiệp Quốc Phòng"
    },
    {
      "code": "CCB",
      "name": "Cao Đẳng Công Nghiệp Thái Nguyên"
    },
    {
      "code": "CTP",
      "name": "Cao Đẳng Công Nghiệp Thực Phẩm"
    },
    {
      "code": "CCP",
      "name": "Cao Đẳng Công Nghiệp Tuy Hòa"
    },
    {
      "code": "CCX",
      "name": "Cao Đẳng Công Nghiệp và Xây Dựng"
    },
    {
      "code": "CCV",
      "name": "Cao Đẳng Công Nghiệp Việt Đức"
    },
    {
      "code": "CES",
      "name": "Cao Đẳng Công Thương TPHCM"
    },
    {
      "code": "CEO",
      "name": "Cao Đẳng Đại Việt"
    },
    {
      "code": "CSG",
      "name": "Cao Đẳng Đại Việt Sài Gòn"
    },
    {
      "code": "CDD",
      "name": "Cao Đẳng Dân Lập Kinh Tế Kỹ Thuật Đông Du Đà Nẵng"
    },
    {
      "code": "CLD",
      "name": "Cao Đẳng Điện Lực Miền Trung"
    },
    {
      "code": "CDE",
      "name": "Cao Đẳng Điện Lực TPHCM"
    },
    {
      "code": "CLH",
      "name": "Cao Đẳng Điện Tử - Điện Lạnh Hà Nội"
    },
    {
      "code": "CDH",
      "name": "Cao Đẳng Du Lịch Hà Nội"
    },
    {
      "code": "CKS",
      "name": "Cao Đẳng Du Lịch và Thương Mại"
    },
    {
      "code": "CDU",
      "name": "Cao Đẳng Dược Phú Thọ"
    },
    {
      "code": "CYS",
      "name": "Cao Đẳng Dược Trung Ương"
    },
    {
      "code": "CGS",
      "name": "Cao Đẳng Giao Thông Vận Tải 3"
    },
    {
      "code": "CGD",
      "name": "Cao Đẳng Giao Thông Vận Tải II"
    },
    {
      "code": "CGN",
      "name": "Cao Đẳng Giao Thông Vận Tải Miền Trung"
    },
    {
      "code": "CGT",
      "name": "Cao Đẳng Giao Thông Vận Tải TPHCM"
    },
    {
      "code": "C21",
      "name": "Cao Đẳng Hải Dương"
    },
    {
      "code": "CHH",
      "name": "Cao Đẳng Hàng Hải I"
    },
    {
      "code": "CNA",
      "name": "Cao Đẳng Hoan Châu"
    },
    {
      "code": "CDT0407",
      "name": "Cao Đẳng Kinh Tế – Kế Hoạch Đà Nẵng"
    },
    {
      "code": "DTU",
      "name": "Cao Đẳng Kinh Tế – Kỹ Thuật – Đại Học Thái Nguyên"
    },
    {
      "code": "CEC",
      "name": "Cao Đẳng Kinh Tế – Kỹ Thuật Cần Thơ"
    },
    {
      "code": "CKN",
      "name": "Cao Đẳng Kinh Tế – Kỹ Thuật Hà Nội"
    },
    {
      "code": "CKQ",
      "name": "Cao Đẳng Kinh Tế – Kỹ Thuật Quảng Nam"
    },
    {
      "code": "CTH",
      "name": "Cao Đẳng Kinh Tế – Kỹ Thuật Thương Mại"
    },
    {
      "code": "CTW",
      "name": "Cao Đẳng Kinh Tế - Kỹ Thuật Trung Ương"
    },
    {
      "code": "CKT",
      "name": "Cao Đẳng Kinh Tế – Tài Chính Thái Nguyên"
    },
    {
      "code": "CKV",
      "name": "Cao Đẳng Kinh Tế – Tài Chính Vĩnh Long"
    },
    {
      "code": "CCK",
      "name": "Cao Đẳng Kinh Tế Công Nghiệp Hà Nội"
    },
    {
      "code": "CKD",
      "name": "Cao Đẳng Kinh Tế Đối Ngoại"
    },
    {
      "code": "CDB",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Điện Biên"
    },
    {
      "code": "CKG",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Kiên Giang"
    },
    {
      "code": "CKZ",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Lâm Đồng"
    },
    {
      "code": "CKM",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Miền Nam"
    },
    {
      "code": "CPP",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Phú Thọ"
    },
    {
      "code": "CPL",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật TP HCM"
    },
    {
      "code": "CCS",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Vinatex TPHCM"
    },
    {
      "code": "CKA",
      "name": "Cao Đẳng Kinh Tế Kỹ Thuật Vĩnh Phúc"
    },
    {
      "code": "CEP",
      "name": "Cao Đẳng Kinh Tế TPHCM"
    },
    {
      "code": "CKO",
      "name": "Cao Đẳng Kinh Tế- Kỹ Thuật Kon Tum"
    },
    {
      "code": "CET",
      "name": "Cao Đẳng Kinh Tế-Công Nghệ TPHCM"
    },
    {
      "code": "CKC",
      "name": "Cao Đẳng Kỹ Thuật Cao Thắng"
    },
    {
      "code": "CCE",
      "name": "Cao Đẳng Kỹ Thuật Công Nghiệp"
    },
    {
      "code": "CCQ",
      "name": "Cao Đẳng Kỹ Thuật Công Nghiệp Quảng Ngãi"
    },
    {
      "code": "CKP",
      "name": "Cao Đẳng Kỹ Thuật Lý Tự Trọng TPHCM"
    },
    {
      "code": "CVX",
      "name": "Cao Đẳng Kỹ Thuật-Công Nghệ Vạn Xuân"
    },
    {
      "code": "CLV",
      "name": "Cao Đẳng Lạc Việt"
    },
    {
      "code": "CLT",
      "name": "Cao Đẳng Lương Thực Thực Phẩm"
    },
    {
      "code": "CMH",
      "name": "Cao Đẳng Múa Việt Nam"
    },
    {
      "code": "CDN",
      "name": "Cao Đẳng Mỹ Thuật Trang Trí Đồng Nai"
    },
    {
      "code": "CNT",
      "name": "Cao Đẳng Nghệ Thuật Hà Nội"
    },
    {
      "code": "CNC",
      "name": "Cao Đẳng Ngoại Ngữ – Công Nghệ Việt Nhật"
    },
    {
      "code": "CDP",
      "name": "Cao Đẳng Nông Lâm Đông Bắc"
    },
    {
      "code": "CNN",
      "name": "Cao Đẳng Nông Nghiệp Nam Bộ"
    },
    {
      "code": "CNP",
      "name": "Cao Đẳng Nông Nghiệp và Phát Triển Nông Thôn Bắc Bộ"
    },
    {
      "code": "CPT",
      "name": "Cao Đẳng Phát Thanh Truyền Hình I"
    },
    {
      "code": "CPS",
      "name": "Cao Đẳng Phát Thanh Truyền Hình II"
    },
    {
      "code": "CPN",
      "name": "Cao Đẳng Phương Đông – Đà Nẵng"
    },
    {
      "code": "CPD",
      "name": "Cao Đẳng Phương Đông -Quảng Nam"
    },
    {
      "code": "C14",
      "name": "Cao Đẳng Sơn La"
    },
    {
      "code": "C52",
      "name": "Cao Đẳng Sư Phạm Bà Rịa – Vũng Tàu"
    },
    {
      "code": "C19",
      "name": "Cao Đẳng Sư Phạm Bắc Ninh"
    },
    {
      "code": "C43",
      "name": "Cao Đẳng Sư Phạm Bình Phước"
    },
    {
      "code": "C61",
      "name": "Cao Đẳng Sư Phạm Cà Mau"
    },
    {
      "code": "C06",
      "name": "Cao Đẳng Sư Phạm Cao Bằng"
    },
    {
      "code": "C42",
      "name": "Cao Đẳng Sư Phạm Đà Lạt"
    },
    {
      "code": "C40",
      "name": "Cao Đẳng Sư Phạm Đăk Lăk"
    },
    {
      "code": "C62",
      "name": "Cao Đẳng Sư Phạm Điện Biên"
    },
    {
      "code": "C38",
      "name": "Cao Đẳng Sư Phạm Gia Lai"
    },
    {
      "code": "C05",
      "name": "Cao Đẳng Sư Phạm Hà Giang"
    },
    {
      "code": "C24",
      "name": "Cao Đẳng Sư Phạm Hà Nam"
    },
    {
      "code": "C20",
      "name": "Cao Đẳng Sư Phạm Hà Tây"
    },
    {
      "code": "C23",
      "name": "Cao Đẳng Sư Phạm Hòa Bình"
    },
    {
      "code": "C22",
      "name": "Cao Đẳng Sư Phạm Hưng Yên"
    },
    {
      "code": "C54",
      "name": "Cao Đẳng Sư Phạm Kiên Giang"
    },
    {
      "code": "C36",
      "name": "Cao Đẳng Sư Phạm Kon Tum"
    },
    {
      "code": "C10",
      "name": "Cao Đẳng Sư Phạm Lạng Sơn"
    },
    {
      "code": "C08",
      "name": "Cao Đẳng Sư Phạm Lào Cai"
    },
    {
      "code": "C49",
      "name": "Cao Đẳng Sư Phạm Long An"
    },
    {
      "code": "C25",
      "name": "Cao Đẳng Sư Phạm Nam Định"
    },
    {
      "code": "C29",
      "name": "Cao Đẳng Sư Phạm Nghệ An"
    },
    {
      "code": "C18",
      "name": "Cao Đẳng Sư Phạm Ngô Gia Tự Bắc Giang"
    },
    {
      "code": "C41",
      "name": "Cao Đẳng Sư Phạm Nha Trang"
    },
    {
      "code": "C45",
      "name": "Cao Đẳng Sư Phạm Ninh Thuận"
    },
    {
      "code": "C17",
      "name": "Cao Đẳng Sư Phạm Quảng Ninh"
    },
    {
      "code": "C32",
      "name": "Cao Đẳng Sư Phạm Quảng Trị"
    },
    {
      "code": "C59",
      "name": "Cao Đẳng Sư Phạm Sóc Trăng"
    },
    {
      "code": "C46",
      "name": "Cao Đẳng Sư Phạm Tây Ninh"
    },
    {
      "code": "C26",
      "name": "Cao Đẳng Sư Phạm Thái Bình"
    },
    {
      "code": "C12",
      "name": "Cao Đẳng Sư Phạm Thái Nguyên"
    },
    {
      "code": "C33",
      "name": "Cao Đẳng Sư Phạm Thừa Thiên Huế"
    },
    {
      "code": "CM1",
      "name": "Cao Đẳng Sư Phạm Trung Ương"
    },
    {
      "code": "CM3",
      "name": "Cao Đẳng Sư Phạm Trung Ương TPHCM"
    },
    {
      "code": "C09",
      "name": "Cao Đẳng Sư Phạm Tuyên Quang"
    },
    {
      "code": "CM2",
      "name": "Cao Đẳng Sư Phạm TW Nha Trang"
    },
    {
      "code": "C57",
      "name": "Cao Đẳng Sư Phạm Vĩnh Long"
    },
    {
      "code": "C16",
      "name": "Cao Đẳng Sư Phạm Vĩnh Phúc"
    },
    {
      "code": "C13",
      "name": "Cao Đẳng Sư Phạm Yên Bái"
    },
    {
      "code": "CTS",
      "name": "Cao Đẳng Tài Chính Hải Quan"
    },
    {
      "code": "CMM",
      "name": "Cao Đẳng Tài Nguyên và Môi Trường Miền Trung"
    },
    {
      "code": "CTO",
      "name": "Cao Đẳng Thể DụcThể ThaoThanh Hóa"
    },
    {
      "code": "CTE",
      "name": "Cao Đẳng Thống Kê"
    },
    {
      "code": "CMS",
      "name": "Cao Đẳng Thương Mại"
    },
    {
      "code": "CTM",
      "name": "Cao Đẳng Thương Mại và Du Lịch"
    },
    {
      "code": "CMD",
      "name": "Cao Đẳng Thương Mại Và Du Lịch Hà Nội"
    },
    {
      "code": "CTL",
      "name": "Cao Đẳng Thủy Lợi Bắc Bộ"
    },
    {
      "code": "CSB",
      "name": "Cao Đẳng Thủy Sản"
    },
    {
      "code": "CDT0131",
      "name": "Cao Đẳng Truyền Hình"
    },
    {
      "code": "CDA",
      "name": "Cao Đẳng Tư Thục Đức Trí"
    },
    {
      "code": "CVL",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Đăk Lăk"
    },
    {
      "code": "CVY",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Du Lịch Yên Bái"
    },
    {
      "code": "CVV",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Nghệ An"
    },
    {
      "code": "CVB",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Tây Bắc"
    },
    {
      "code": "CNB",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Thái Bình"
    },
    {
      "code": "CVN",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật TPHCM"
    },
    {
      "code": "CVD",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật và Du Lịch Hạ Long"
    },
    {
      "code": "CDK",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật và Du Lịch Nha Trang"
    },
    {
      "code": "CVS",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật và Du Lịch Sài Gòn"
    },
    {
      "code": "CNV",
      "name": "Cao Đẳng Văn Hóa Nghệ Thuật Việt Bắc"
    },
    {
      "code": "CVH",
      "name": "Cao đẳng Văn Hóa, Thể Thao Và Du Lịch Nguyễn Du"
    },
    {
      "code": "CDV",
      "name": "Cao Đẳng Viễn Đông"
    },
    {
      "code": "CDT",
      "name": "Cao Đẳng Xây Dựng Công Trình Đô Thị"
    },
    {
      "code": "CXN",
      "name": "Cao Đẳng Xây Dựng Nam Định"
    },
    {
      "code": "CXH",
      "name": "Cao Đẳng Xây Dựng Số 1"
    },
    {
      "code": "CXS",
      "name": "Cao Đẳng Xây Dựng Số 2"
    },
    {
      "code": "CYB",
      "name": "Cao Đẳng Y Tế Bạc Liêu"
    },
    {
      "code": "CBM",
      "name": "Cao Đẳng Y Tế Bạch Mai"
    },
    {
      "code": "CYR",
      "name": "Cao Đẳng Y Tế Bình Định"
    },
    {
      "code": "CBY",
      "name": "Cao Đẳng Y Tế Bình Dương"
    },
    {
      "code": "CYX",
      "name": "Cao Đẳng Y Tế Bình Thuận"
    },
    {
      "code": "CMY",
      "name": "Cao Đẳng Y Tế Cà Mau"
    },
    {
      "code": "CYC",
      "name": "Cao Đẳng Y Tế Cần Thơ"
    },
    {
      "code": "CDY",
      "name": "Cao Đẳng Y Tế Điện Biên"
    },
    {
      "code": "CYD",
      "name": "Cao Đẳng Y Tế Đồng Nai"
    },
    {
      "code": "CYA",
      "name": "Cao Đẳng Y Tế Đồng Tháp"
    },
    {
      "code": "CYM",
      "name": "Cao Đẳng Y Tế Hà Đông"
    },
    {
      "code": "CYH",
      "name": "Cao Đẳng Y Tế Hà Nam"
    },
    {
      "code": "CYZ",
      "name": "Cao Đẳng Y Tế Hà Nội"
    },
    {
      "code": "CYN",
      "name": "Cao Đẳng Y Tế Hà Tĩnh"
    },
    {
      "code": "CYF",
      "name": "Cao Đẳng Y Tế Hải Phòng"
    },
    {
      "code": "CYY",
      "name": "Cao Đẳng Y Tế Huế"
    },
    {
      "code": "CHY",
      "name": "Cao Đẳng Y Tế Hưng Yên"
    },
    {
      "code": "CYK",
      "name": "Cao Đẳng Y Tế Khánh Hòa"
    },
    {
      "code": "CYG",
      "name": "Cao Đẳng Y Tế Kiên Giang"
    },
    {
      "code": "CLY",
      "name": "Cao Đẳng Y Tế Lâm Đồng"
    },
    {
      "code": "CYL",
      "name": "Cao Đẳng Y Tế Lạng Sơn"
    },
    {
      "code": "CNY",
      "name": "Cao Đẳng Y Tế Ninh Bình"
    },
    {
      "code": "CYP",
      "name": "Cao Đẳng Y Tế Phú Thọ"
    },
    {
      "code": "CYU",
      "name": "Cao Đẳng Y Tế Quảng Nam"
    },
    {
      "code": "CYQ",
      "name": "Cao Đẳng Y Tế Quảng Ninh"
    },
    {
      "code": "YSL",
      "name": "Cao Đẳng Y Tế Sơn La"
    },
    {
      "code": "CYE",
      "name": "Cao Đẳng Y Tế Thái Bình"
    },
    {
      "code": "CYI",
      "name": "Cao Đẳng Y Tế Thái Nguyên"
    },
    {
      "code": "CYT",
      "name": "Cao Đẳng Y Tế Thanh Hóa"
    },
    {
      "code": "CYV",
      "name": "Cao Đẳng Y Tế Tiền Giang"
    },
    {
      "code": "YTV",
      "name": "Cao Đẳng Y Tế Trà Vinh"
    },
    {
      "code": "TAG",
      "name": "Đại Học An Giang"
    },
    {
      "code": "ANS",
      "name": "Đại Học An Ninh Nhân Dân"
    },
    {
      "code": "BUV",
      "name": "Đại Học Anh Quốc Việt Nam"
    },
    {
      "code": "BVU",
      "name": "Đại Học Bà Rịa – Vũng Tàu"
    },
    {
      "code": "DBL",
      "name": "Đại Học Bạc Liêu"
    },
    {
      "code": "DDK",
      "name": "Đại Học Bách Khoa – Đại Học Đà Nẵng"
    },
    {
      "code": "QSB",
      "name": "Đại Học Bách Khoa – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "BKA",
      "name": "Đại Học Bách Khoa Hà Nội"
    },
    {
      "code": "DBD",
      "name": "Đại Học Bình Dương"
    },
    {
      "code": "BMU",
      "name": "Đại học Buôn Ma Thuột"
    },
    {
      "code": "TCT",
      "name": "Đại Học Cần Thơ"
    },
    {
      "code": "CSS",
      "name": "Đại Học Cảnh Sát Nhân Dân"
    },
    {
      "code": "DCA",
      "name": "Đại Học Chu Văn An"
    },
    {
      "code": "LDA",
      "name": "Đại Học Công Đoàn"
    },
    {
      "code": "DDA",
      "name": "Đại Học Công Nghệ Đông Á"
    },
    {
      "code": "DCD",
      "name": "Đại Học Công Nghệ Đồng Nai"
    },
    {
      "code": "GTA",
      "name": "Đại học Công nghệ Giao thông vận tải"
    },
    {
      "code": "DMD",
      "name": "Đại học Công nghệ Miền Đông"
    },
    {
      "code": "DSG",
      "name": "Đại Học Công Nghệ Sài Gòn"
    },
    {
      "code": "QSC",
      "name": "Đại Học Công Nghệ Thông Tin – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "DTC",
      "name": "Đại học Công Nghệ Thông Tin và Truyền Thông – Đại Học Thái Nguyên"
    },
    {
      "code": "VKU",
      "name": "Đại học Công nghệ Thông tin và Truyền thông Việt Hàn - Đại học Đà Nẵng"
    },
    {
      "code": "DKC",
      "name": "Đại học Công Nghệ TPHCM"
    },
    {
      "code": "DCQ",
      "name": "Đại Học Công Nghệ và Quản Lý Hữu Nghị"
    },
    {
      "code": "DVX",
      "name": "Đại Học Công Nghệ Vạn Xuân"
    },
    {
      "code": "CCM",
      "name": "Đại Học Công Nghiệp Dệt May Hà Nội"
    },
    {
      "code": "DCN",
      "name": "Đại Học Công Nghiệp Hà Nội"
    },
    {
      "code": "DDM",
      "name": "Đại Học Công Nghiệp Quảng Ninh"
    },
    {
      "code": "DCT",
      "name": "Đại Học Công Nghiệp Thực Phẩm TPHCM"
    },
    {
      "code": "IUH",
      "name": "Đại Học Công Nghiệp TPHCM"
    },
    {
      "code": "VHD",
      "name": "Đại Học Công Nghiệp Việt Hung"
    },
    {
      "code": "VUI",
      "name": "Đại Học Công Nghiệp Việt Trì"
    },
    {
      "code": "DCV",
      "name": "Đại học Công nghiệp Vinh"
    },
    {
      "code": "DCL",
      "name": "Đại Học Cửu Long"
    },
    {
      "code": "TDL",
      "name": "Đại Học Đà Lạt"
    },
    {
      "code": "DDN",
      "name": "Đại Học Đại Nam"
    },
    {
      "code": "DHP",
      "name": "Đại Học Dân Lập Hải Phòng"
    },
    {
      "code": "DPX",
      "name": "Đại Học Dân Lập Phú Xuân"
    },
    {
      "code": "DPD",
      "name": "Đại Học Dân Lập Phương Đông"
    },
    {
      "code": "PVU",
      "name": "Đại Học Dầu Khí Việt Nam"
    },
    {
      "code": "DDL",
      "name": "Đại Học Điện Lực"
    },
    {
      "code": "YDD",
      "name": "Đại Học Điều Dưỡng Nam Định"
    },
    {
      "code": "DAD",
      "name": "Đại Học Đông Á"
    },
    {
      "code": "DDU",
      "name": "Đại Học Đông Đô"
    },
    {
      "code": "DNU",
      "name": "Đại Học Đồng Nai"
    },
    {
      "code": "SPD",
      "name": "Đại Học Đồng Tháp"
    },
    {
      "code": "DKH",
      "name": "Đại Học Dược Hà Nội"
    },
    {
      "code": "DDT",
      "name": "Đại Học Duy Tân"
    },
    {
      "code": "FPT",
      "name": "Đại Học FPT"
    },
    {
      "code": "GDU",
      "name": "Đại Học Gia Định"
    },
    {
      "code": "GHA",
      "name": "Đại Học Giao Thông Vận Tải ( Cơ sở Phía Bắc )"
    },
    {
      "code": "GSA",
      "name": "Đại Học Giao Thông Vận Tải ( Cơ sở Phía Nam)"
    },
    {
      "code": "GTS",
      "name": "Đại Học Giao Thông Vận Tải TPHCM"
    },
    {
      "code": "DHH",
      "name": "Đại Học Hà Hoa Tiên"
    },
    {
      "code": "HLU",
      "name": "Đại Học Hạ Long"
    },
    {
      "code": "NHF",
      "name": "Đại Học Hà Nội"
    },
    {
      "code": "HHT",
      "name": "Đại Học Hà Tĩnh"
    },
    {
      "code": "DKT",
      "name": "Đại Học Hải Dương"
    },
    {
      "code": "THP",
      "name": "Đại Học Hải Phòng"
    },
    {
      "code": "HHA",
      "name": "Đại Học Hàng Hải Việt Nam"
    },
    {
      "code": "ETU",
      "name": "Đại Học Hòa Bình"
    },
    {
      "code": "DNB",
      "name": "Đại Học Hoa Lư"
    },
    {
      "code": "HSU",
      "name": "Đại Học Hoa Sen"
    },
    {
      "code": "HDT",
      "name": "Đại Học Hồng Đức"
    },
    {
      "code": "THV",
      "name": "Đại Học Hùng Vương"
    },
    {
      "code": "DHV",
      "name": "Đại học Hùng Vương - TPHCM"
    },
    {
      "code": "UKH",
      "name": "Đại học Khánh Hòa"
    },
    {
      "code": "DHT",
      "name": "Đại Học Khoa Học – Đại Học Huế"
    },
    {
      "code": "DTZ",
      "name": "Đại Học Khoa Học – Đại Học Thái Nguyên"
    },
    {
      "code": "QST",
      "name": "Đại Học Khoa Học Tự Nhiên – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "KCN",
      "name": "Đại Học Khoa Học Và Công Nghệ Hà Nội"
    },
    {
      "code": "QSX",
      "name": "Đại Học Khoa Học Xã Hội và Nhân Văn – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "DKS",
      "name": "Đại học Kiểm Sát Hà Nội"
    },
    {
      "code": "TKG",
      "name": "Đại học Kiên Giang"
    },
    {
      "code": "KTD",
      "name": "Đại Học Kiến Trúc Đà Nẵng"
    },
    {
      "code": "KTA",
      "name": "Đại Học Kiến Trúc Hà Nội"
    },
    {
      "code": "KTS",
      "name": "Đại Học Kiến Trúc TPHCM"
    },
    {
      "code": "UKB",
      "name": "Đại Học Kinh Bắc"
    },
    {
      "code": "DQK",
      "name": "Đại Học Kinh Doanh và Công Nghệ Hà Nội"
    },
    {
      "code": "DTE",
      "name": "Đại Học Kinh Tế  & Quản Trị Kinh Doanh - Đại Học Thái Nguyên"
    },
    {
      "code": "DDQ",
      "name": "Đại Học Kinh Tế – Đại Học Đà Nẵng"
    },
    {
      "code": "DHK",
      "name": "Đại Học Kinh Tế – Đại Học Huế"
    },
    {
      "code": "QSK",
      "name": "Đại học Kinh Tế – Luật – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "UEF",
      "name": "Đại Học Kinh Tế -Tài Chính TPHCM"
    },
    {
      "code": "DLA",
      "name": "Đại Học Kinh Tế Công Nghiệp Long An"
    },
    {
      "code": "DKB",
      "name": "Đại Học Kinh Tế Kỹ Thuật Bình Dương"
    },
    {
      "code": "DKK",
      "name": "Đại Học Kinh Tế Kỹ Thuật Công Nghiệp"
    },
    {
      "code": "CEA",
      "name": "Đại học Kinh Tế Nghệ An"
    },
    {
      "code": "KHA",
      "name": "Đại Học Kinh Tế Quốc Dân"
    },
    {
      "code": "KSA",
      "name": "Đại Học Kinh Tế TPHCM"
    },
    {
      "code": "KSV",
      "name": "Đại học Kinh Tế TPHCM - Phân hiệu Vĩnh Long"
    },
    {
      "code": "HCB",
      "name": "Đại Học Kỹ Thuật - Hậu Cần Công An Nhân Dân ( Phía Bắc )"
    },
    {
      "code": "HCN",
      "name": "Đại Học Kỹ Thuật - Hậu Cần Công An Nhân Dân ( Phía Nam )"
    },
    {
      "code": "KCC",
      "name": "Đại học Kỹ Thuật Công Nghệ Cần Thơ"
    },
    {
      "code": "DTK",
      "name": "Đại Học Kỹ Thuật Công Nghiệp – Đại Học Thái Nguyên"
    },
    {
      "code": "YDN",
      "name": "Đại học Kỹ thuật Y Dược Đà Nẵng"
    },
    {
      "code": "DKY",
      "name": "Đại Học Kỹ Thuật Y Tế Hải Dương"
    },
    {
      "code": "DLH",
      "name": "Đại Học Lạc Hồng"
    },
    {
      "code": "LNH",
      "name": "Đại Học Lâm Nghiệp ( Cơ sở 1 )"
    },
    {
      "code": "LNS",
      "name": "Đại Học Lâm Nghiệp ( Cơ sở 2 )"
    },
    {
      "code": "DLX",
      "name": "Đại Học Lao Động – Xã Hội ( Cơ sở Hà Nội )"
    },
    {
      "code": "DLS",
      "name": "Đại Học Lao Động – Xã Hội ( Cơ sở phía Nam)"
    },
    {
      "code": "DLT",
      "name": "Đại Học Lao Động – Xã Hội ( Cơ sở Sơn Tây )"
    },
    {
      "code": "DHA",
      "name": "Đại học Luật - Đại Học Huế"
    },
    {
      "code": "LPH",
      "name": "Đại Học Luật Hà Nội"
    },
    {
      "code": "LPS",
      "name": "Đại Học Luật TPHCM"
    },
    {
      "code": "DTV",
      "name": "Đại Học Lương Thế Vinh"
    },
    {
      "code": "MDA",
      "name": "Đại Học Mỏ Địa Chất"
    },
    {
      "code": "MBS",
      "name": "Đại Học Mở TPHCM"
    },
    {
      "code": "MTC",
      "name": "Đại Học Mỹ Thuật Công Nghiệp"
    },
    {
      "code": "MCA",
      "name": "Đại Học Mỹ Thuật Công Nghiệp Á Châu"
    },
    {
      "code": "MTS",
      "name": "Đại Học Mỹ Thuật TPHCM"
    },
    {
      "code": "MTH",
      "name": "Đại Học Mỹ Thuật Việt Nam"
    },
    {
      "code": "DNC",
      "name": "Đại học Nam Cần Thơ"
    },
    {
      "code": "NHS",
      "name": "Đại Học Ngân Hàng TPHCM"
    },
    {
      "code": "DHN",
      "name": "Đại Học Nghệ Thuật – Đại Học Huế"
    },
    {
      "code": "DDF",
      "name": "Đại Học Ngoại Ngữ – Đại Học Đà Nẵng"
    },
    {
      "code": "DHF",
      "name": "Đại Học Ngoại Ngữ – Đại Học Huế"
    },
    {
      "code": "DNT",
      "name": "Đại Học Ngoại Ngữ – Tin Học TPHCM"
    },
    {
      "code": "NTH",
      "name": "Đại Học Ngoại Thương ( Cơ sở phía Bắc )"
    },
    {
      "code": "NTS",
      "name": "Đại Học Ngoại Thương (phía Nam)"
    },
    {
      "code": "LBS",
      "name": "Đại học Nguyễn Huệ"
    },
    {
      "code": "NTT",
      "name": "Đại Học Nguyễn Tất Thành"
    },
    {
      "code": "NTU",
      "name": "Đại Học Nguyễn Trãi"
    },
    {
      "code": "TSN",
      "name": "Đại Học Nha Trang"
    },
    {
      "code": "DNV",
      "name": "Đại Học Nội Vụ Hà Nội"
    },
    {
      "code": "DHL",
      "name": "Đại Học Nông Lâm – Đại Học Huế"
    },
    {
      "code": "DTN",
      "name": "Đại Học Nông Lâm – Đại Học Thái Nguyên"
    },
    {
      "code": "DBG",
      "name": "Đại học Nông Lâm Bắc Giang"
    },
    {
      "code": "NLS",
      "name": "Đại Học Nông Lâm TPHCM"
    },
    {
      "code": "DPQ",
      "name": "Đại Học Phạm Văn Đồng"
    },
    {
      "code": "DPC",
      "name": "Đại Học Phan Châu Trinh"
    },
    {
      "code": "DPT",
      "name": "Đại Học Phan Thiết"
    },
    {
      "code": "PKA",
      "name": "Đại Học Phenikaa"
    },
    {
      "code": "PCH1",
      "name": "Đại Học Phòng Cháy Chữa Cháy ( Hệ Dân sự Phía Bắc )"
    },
    {
      "code": "PCH",
      "name": "Đại Học Phòng Cháy Chữa Cháy ( Phía Bắc )"
    },
    {
      "code": "PCS1",
      "name": "Đại Học Phòng Cháy Chữa Cháy (Hệ Dân sự Phía Nam)"
    },
    {
      "code": "PCS",
      "name": "Đại Học Phòng Cháy Chữa Cháy (phía Nam)"
    },
    {
      "code": "DPY",
      "name": "Đại Học Phú Yên"
    },
    {
      "code": "DQB",
      "name": "Đại Học Quảng Bình"
    },
    {
      "code": "DQU",
      "name": "Đại Học Quảng Nam"
    },
    {
      "code": "DQT",
      "name": "Đại Học Quang Trung"
    },
    {
      "code": "QSQ",
      "name": "Đại Học Quốc Tế – Đại Học Quốc Gia TPHCM"
    },
    {
      "code": "DBH",
      "name": "Đại Học Quốc Tế Bắc Hà"
    },
    {
      "code": "HIU",
      "name": "Đại Học Quốc Tế Hồng Bàng"
    },
    {
      "code": "EIU",
      "name": "Đại Học Quốc Tế Miền Đông"
    },
    {
      "code": "RMU",
      "name": "Đại Học Quốc Tế RMIT Việt Nam"
    },
    {
      "code": "SIU",
      "name": "Đại Học Quốc Tế Sài Gòn"
    },
    {
      "code": "DQN",
      "name": "Đại Học Quy Nhơn"
    },
    {
      "code": "RHM",
      "name": "Đại Học Răng – Hàm – Mặt"
    },
    {
      "code": "SGD",
      "name": "Đại Học Sài Gòn"
    },
    {
      "code": "SKD",
      "name": "Đại Học Sân Khấu Điện Ảnh Hà Nội"
    },
    {
      "code": "DSD",
      "name": "Đại Học Sân Khấu Điện Ảnh TPHCM"
    },
    {
      "code": "SDU",
      "name": "Đại học Sao Đỏ"
    },
    {
      "code": "DDS",
      "name": "Đại Học Sư Phạm – Đại Học Đà Nẵng"
    },
    {
      "code": "DHS",
      "name": "Đại Học Sư Phạm – Đại Học Huế"
    },
    {
      "code": "DTS",
      "name": "Đại Học Sư Phạm – Đại Học Thái Nguyên"
    },
    {
      "code": "SPH",
      "name": "Đại Học Sư Phạm Hà Nội"
    },
    {
      "code": "SP2",
      "name": "Đại Học Sư Phạm Hà Nội 2"
    },
    {
      "code": "DSK",
      "name": "Đại học Sư phạm Kỹ thuật - Đại học Đà Nẵng"
    },
    {
      "code": "SKH",
      "name": "Đại Học Sư Phạm Kỹ Thuật Hưng Yên"
    },
    {
      "code": "SKN",
      "name": "Đại Học Sư Phạm Kỹ Thuật Nam Định"
    },
    {
      "code": "SPK",
      "name": "Đại Học Sư Phạm Kỹ Thuật TPHCM"
    },
    {
      "code": "SKV",
      "name": "Đại Học Sư Phạm Kỹ Thuật Vinh"
    },
    {
      "code": "VLU",
      "name": "Đại Học Sư Phạm Kỹ Thuật Vĩnh Long"
    },
    {
      "code": "GNT",
      "name": "Đại Học Sư Phạm Nghệ Thuật Trung Ương"
    },
    {
      "code": "TDH",
      "name": "Đại Học Sư Phạm Thể Dục Thể Thao Hà Nội"
    },
    {
      "code": "STS",
      "name": "Đại Học Sư Phạm Thể Dục Thể Thao TPHCM"
    },
    {
      "code": "SPS",
      "name": "Đại Học Sư Phạm TPHCM"
    },
    {
      "code": "DFA",
      "name": "Đại học Tài Chính – Quản Trị Kinh Doanh"
    },
    {
      "code": "UFA",
      "name": "Đại học Tài Chính Kế Toán"
    },
    {
      "code": "DMS",
      "name": "Đại Học Tài Chính Marketing"
    },
    {
      "code": "FBU",
      "name": "Đại Học Tài Chính Ngân Hàng Hà Nội"
    },
    {
      "code": "DMT",
      "name": "Đại học Tài Nguyên và Môi Trường Hà Nội"
    },
    {
      "code": "TTU",
      "name": "Đại học Tân Tạo"
    },
    {
      "code": "TQU",
      "name": "Đại học Tân Trào"
    },
    {
      "code": "TTB",
      "name": "Đại Học Tây Bắc"
    },
    {
      "code": "DTD",
      "name": "Đại Học Tây Đô"
    },
    {
      "code": "TTN",
      "name": "Đại Học Tây Nguyên"
    },
    {
      "code": "DTB",
      "name": "Đại Học Thái Bình"
    },
    {
      "code": "TBD",
      "name": "Đại Học Thái Bình Dương"
    },
    {
      "code": "DTL",
      "name": "Đại Học Thăng Long"
    },
    {
      "code": "TDD",
      "name": "Đại học Thành Đô"
    },
    {
      "code": "DDB",
      "name": "Đại Học Thành Đông"
    },
    {
      "code": "TDB",
      "name": "Đại Học Thể Dục Thể Thao Bắc Ninh"
    },
    {
      "code": "TTD",
      "name": "Đại Học Thể Dục Thể Thao Đà Nẵng"
    },
    {
      "code": "TDS",
      "name": "Đại Học Thể Dục Thể Thao TPHCM"
    },
    {
      "code": "TDM",
      "name": "Đại học Thủ Dầu Một"
    },
    {
      "code": "HNM",
      "name": "Đại học Thủ Đô Hà Nội"
    },
    {
      "code": "TMA",
      "name": "Đại Học Thương Mại"
    },
    {
      "code": "TLA",
      "name": "Đại Học Thủy Lợi ( Cơ sở 1 )"
    },
    {
      "code": "TLS",
      "name": "Đại Học Thủy Lợi ( Cơ sở 2 )"
    },
    {
      "code": "TTG",
      "name": "Đại Học Tiền Giang"
    },
    {
      "code": "DTT",
      "name": "Đại Học Tôn Đức Thắng"
    },
    {
      "code": "DVT",
      "name": "Đại Học Trà Vinh"
    },
    {
      "code": "DVP",
      "name": "Đại Học Trưng Vương"
    },
    {
      "code": "DVH",
      "name": "Đại Học Văn Hiến"
    },
    {
      "code": "ZNH",
      "name": "Đại Học Văn Hóa – Nghệ Thuật Quân Đội"
    },
    {
      "code": "VHH",
      "name": "Đại Học Văn Hóa Hà Nội"
    },
    {
      "code": "VHS",
      "name": "Đại Học Văn Hóa TPHCM"
    },
    {
      "code": "DVD",
      "name": "Đại Học Văn Hóa, Thể Thao Và Du Lịch Thanh Hóa"
    },
    {
      "code": "DVL",
      "name": "Đại Học Văn Lang"
    },
    {
      "code": "DVB",
      "name": "Đại Học Việt Bắc"
    },
    {
      "code": "VGU",
      "name": "Đại Học Việt Đức"
    },
    {
      "code": "TDV",
      "name": "Đại Học Vinh"
    },
    {
      "code": "VTT",
      "name": "Đại Học Võ Trường Toản"
    },
    {
      "code": "XDA",
      "name": "Đại Học Xây Dựng Hà Nội"
    },
    {
      "code": "MTU",
      "name": "Đại Học Xây Dựng Miền Tây"
    },
    {
      "code": "XDT",
      "name": "Đại Học Xây Dựng Miền Trung"
    },
    {
      "code": "DHY",
      "name": "Đại Học Y Dược – Đại Học Huế"
    },
    {
      "code": "DTY",
      "name": "Đại Học Y Dược – Đại Học Thái Nguyên"
    },
    {
      "code": "YCT",
      "name": "Đại Học Y Dược Cần Thơ"
    },
    {
      "code": "YPB",
      "name": "Đại Học Y Dược Hải Phòng"
    },
    {
      "code": "YTB",
      "name": "Đại Học Y Dược Thái Bình"
    },
    {
      "code": "YDS",
      "name": "Đại Học Y Dược TPHCM"
    },
    {
      "code": "YHB",
      "name": "Đại Học Y Hà Nội"
    },
    {
      "code": "TYS",
      "name": "Đại Học Y Khoa Phạm Ngọc Thạch"
    },
    {
      "code": "THU",
      "name": "Đại học Y khoa Tokyo Việt Nam"
    },
    {
      "code": "YKV",
      "name": "Đại Học Y Khoa Vinh"
    },
    {
      "code": "YTC",
      "name": "Đại Học Y Tế Công Cộng"
    },
    {
      "code": "DYD",
      "name": "Đại Học Yersin Đà Lạt"
    },
    {
      "code": "DTM",
      "name": "ĐH Tài Nguyên môi trường TPHCM"
    },
    {
      "code": "QHI",
      "name": "ĐHQGHN - Đại Học Công Nghệ"
    },
    {
      "code": "QHS",
      "name": "ĐHQGHN - Đại Học Giáo Dục"
    },
    {
      "code": "QHT",
      "name": "ĐHQGHN - Đại Học Khoa Học Tự Nhiên"
    },
    {
      "code": "QHX",
      "name": "ĐHQGHN - Đại Học Khoa Học Xã Hội và Nhân Văn"
    },
    {
      "code": "QHE",
      "name": "ĐHQGHN - Đại Học Kinh Tế"
    },
    {
      "code": "QHF",
      "name": "ĐHQGHN - Đại Học Ngoại Ngữ"
    },
    {
      "code": "VJU",
      "name": "ĐHQGHN - Đại học Việt Nhật"
    },
    {
      "code": "QHY",
      "name": "ĐHQGHN - Đại học Y Dược"
    },
    {
      "code": "IFI",
      "name": "ĐHQGHN - Khoa Quốc tế Pháp ngữ"
    },
    {
      "code": "QHL",
      "name": "ĐHQGHN - Trường Đại học Luật"
    },
    {
      "code": "QHK",
      "name": "ĐHQGHN - Trường Khoa học liên ngành và Nghệ thuật"
    },
    {
      "code": "QHD",
      "name": "ĐHQGHN - Trường Quản trị Và Kinh Doanh"
    },
    {
      "code": "QHQ",
      "name": "ĐHQGHN - Trường Quốc Tế"
    },
    {
      "code": "HVA",
      "name": "Học Viện Âm Nhạc Huế"
    },
    {
      "code": "NVH",
      "name": "Học Viện Âm Nhạc Quốc Gia Việt Nam"
    },
    {
      "code": "ANH",
      "name": "Học Viện An Ninh Nhân Dân"
    },
    {
      "code": "HBT",
      "name": "Học Viện Báo Chí – Tuyên Truyền"
    },
    {
      "code": "BPH",
      "name": "Học Viện Biên Phòng"
    },
    {
      "code": "HVC",
      "name": "Học viện cán bộ TPHCM"
    },
    {
      "code": "CSH",
      "name": "Học Viện Cảnh Sát Nhân Dân"
    },
    {
      "code": "HCP",
      "name": "Học Viện Chính Sách và Phát Triển"
    },
    {
      "code": "HCA",
      "name": "Học Viện Chính Trị Công An Nhân Dân"
    },
    {
      "code": "BVH",
      "name": "Học Viện Công Nghệ Bưu Chính Viễn Thông ( Phía Bắc )"
    },
    {
      "code": "BVS",
      "name": "Học Viện Công Nghệ Bưu Chính Viễn Thông (phía Nam)"
    },
    {
      "code": "HQH",
      "name": "Học Viện Hải Quân"
    },
    {
      "code": "HHK",
      "name": "Học Viện Hàng Không Việt Nam"
    },
    {
      "code": "HCH",
      "name": "Học Viện Hành Chính Quốc Gia ( phía Bắc )"
    },
    {
      "code": "HCS",
      "name": "Học Viện Hành Chính Quốc Gia (phía Nam)"
    },
    {
      "code": "HFH",
      "name": "Học Viện Hậu Cần - Hệ Dân sự"
    },
    {
      "code": "HEH",
      "name": "Học Viện Hậu Cần - Hệ Quân sự"
    },
    {
      "code": "DNH",
      "name": "Học Viện Khoa Học Quân Sự - Hệ Dân sự"
    },
    {
      "code": "NQH",
      "name": "Học Viện Khoa Học Quân Sự - Hệ Quân sự"
    },
    {
      "code": "DQH",
      "name": "Học Viện Kĩ Thuật Quân Sự - Hệ Dân sự"
    },
    {
      "code": "KQH",
      "name": "Học Viện Kĩ Thuật Quân Sự - Hệ Quân sự"
    },
    {
      "code": "KMA",
      "name": "Học Viện Kỹ Thuật Mật Mã"
    },
    {
      "code": "NHH",
      "name": "Học Viện Ngân Hàng"
    },
    {
      "code": "NHP",
      "name": "Học Viên Ngân Hàng ( Phân Viện Phú Yên )"
    },
    {
      "code": "NHB",
      "name": "Học Viện Ngân Hàng Phân Viện Bắc Ninh"
    },
    {
      "code": "HQT",
      "name": "Học Viện Ngoại Giao"
    },
    {
      "code": "HVN",
      "name": "Học Viện Nông Nghiệp Việt Nam"
    },
    {
      "code": "PKH",
      "name": "Học Viện Phòng Không – Không Quân"
    },
    {
      "code": "HPN",
      "name": "Học Viện Phụ Nữ Việt Nam"
    },
    {
      "code": "HVQ",
      "name": "Học Viện Quản Lý Giáo Dục"
    },
    {
      "code": "DYH",
      "name": "Học Viện Quân Y - Hệ Dân sự"
    },
    {
      "code": "YQH",
      "name": "Học Viện Quân Y - Hệ Quân sự"
    },
    {
      "code": "HTC",
      "name": "Học Viện Tài Chính"
    },
    {
      "code": "HTN",
      "name": "Học Viện Thanh Thiếu Niên Việt Nam"
    },
    {
      "code": "LCDF",
      "name": "Học viện Thiết kế và Thời trang London Hà Nội"
    },
    {
      "code": "HTA",
      "name": "Học viện Tòa án"
    },
    {
      "code": "HYD",
      "name": "Học Viện Y Dược Học Cổ Truyền Việt Nam"
    },
    {
      "code": "DDC",
      "name": "Khoa Công Nghệ – Đại Học Đà Nẵng"
    },
    {
      "code": "DDG",
      "name": "Khoa Giáo dục thể chất - Đại học Đà Nẵng"
    },
    {
      "code": "DHC",
      "name": "Khoa Giáo Dục Thể Chất – Đại Học Huế"
    },
    {
      "code": "DHE",
      "name": "Khoa Kỹ thuật và Công nghệ - ĐH Huế"
    },
    {
      "code": "DTQ",
      "name": "Khoa Quốc Tế - Đại Học Thái Nguyên"
    },
    {
      "code": "DHI",
      "name": "Khoa Quốc tế - ĐH Huế"
    },
    {
      "code": "QSY",
      "name": "Khoa Y - Đại học Quốc Gia TPHCM"
    },
    {
      "code": "DDY",
      "name": "Khoa Y Dược – Đại Học Đà Nẵng"
    },
    {
      "code": "NVS",
      "name": "Nhạc Viện TPHCM"
    },
    {
      "code": "DDP",
      "name": "Phân Hiệu Đại Học Đà Nẵng tại Kon Tum"
    },
    {
      "code": "DHQ",
      "name": "Phân Hiệu Đại Học Huế tại Quảng Trị"
    },
    {
      "code": "NLG",
      "name": "Phân hiệu Đại học Nông Lâm TP. HCM tại Gia Lai"
    },
    {
      "code": "NLN",
      "name": "Phân hiệu Đại học Nông Lâm TP. HCM tại Ninh Thuận"
    },
    {
      "code": "DTP",
      "name": "Phân Hiệu Đại Học Thái Nguyên Tại Lào Cai"
    },
    {
      "code": "YHT",
      "name": "Phân hiệu Đại học Y Hà Nội tại Thanh Hóa"
    },
    {
      "code": "DHD",
      "name": "Trường Du Lịch – Đại Học Huế"
    },
    {
      "code": "DTF",
      "name": "Trường Ngoại Ngữ – Đại Học Thái Nguyên"
    },
    {
      "code": "TGH",
      "name": "Trường Sĩ  Quan Tăng – Thiết Giáp"
    },
    {
      "code": "LCS",
      "name": "Trường Sĩ quan Chính trị (hệ dân sự)"
    },
    {
      "code": "LCH",
      "name": "Trường Sĩ Quan Chính Trị - Đại Học Chính Trị"
    },
    {
      "code": "ZCH",
      "name": "Trường Sĩ Quan Công Binh - Hệ Dân sự - Đại học Ngô Quyền"
    },
    {
      "code": "SNH",
      "name": "Trường Sĩ Quan Công Binh - Hệ Quân sự - Đại học Ngô Quyền"
    },
    {
      "code": "DCH",
      "name": "Trường Sĩ Quan Đặc Công"
    },
    {
      "code": "KGC",
      "name": "Trường Sĩ Quan Không Quân - Hệ Cao đẳng"
    },
    {
      "code": "KGH",
      "name": "Trường Sĩ Quan Không Quân - Hệ Đại học"
    },
    {
      "code": "ZPH",
      "name": "Trường Sĩ Quan Kĩ Thuật Quân Sự - Hệ Dân sự - Đại Học Trần Đại Nghĩa"
    },
    {
      "code": "VPH",
      "name": "Trường Sĩ Quan Kĩ Thuật Quân Sự - Hệ Quân sự - Đại Học Trần Đại Nghĩa"
    },
    {
      "code": "LAH",
      "name": "Trường Sĩ Quan Lục Quân 1 - Đại học Trần Quốc Tuấn"
    },
    {
      "code": "LBH",
      "name": "Trường Sĩ Quan Lục Quân 2 - Đại học Nguyễn Huệ"
    },
    {
      "code": "PBH",
      "name": "Trường Sĩ Quan Pháo Binh"
    },
    {
      "code": "HGH",
      "name": "Trường Sĩ Quan Phòng Hóa"
    },
    {
      "code": "TCU",
      "name": "Trường Sĩ Quan Thông Tin - Hệ Dân Sự - Đại Học Thông Tin Liên Lạc"
    },
    {
      "code": "TTH",
      "name": "Trường Sĩ Quan Thông Tin - Hệ Quân sự - Đại Học Thông Tin Liên Lạc"
    },
    {
      "code": "MHN",
      "name": "Viện Đại Học Mở Hà Nội"
    },
    {
      "code": "DDV",
      "name": "Viện nghiên cứu và đào tạo Việt Anh - Đại học Đà Nẵng"
    }
  ]
}
```

### 10. `GET /v1/directory/schools?provinceCode=0001` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/directory/schools?provinceCode=0001`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `15.6 ms` | **Size**: `15140 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=3600`

```json
{
  "items": [
    {
      "code": "S0001001",
      "name": "MN, TH, THCS & THPT Hoa Sen",
      "provinceCode": "0001"
    },
    {
      "code": "S0001002",
      "name": "Phổ thông DTNT Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001003",
      "name": "Phổ thông năng khiếu TDTT Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001004",
      "name": "Phổ thông Nguyễn Trực",
      "provinceCode": "0001"
    },
    {
      "code": "S0001005",
      "name": "Phổ thông Phùng Hưng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001006",
      "name": "Phổ thông Quốc tế Việt Nam",
      "provinceCode": "0001"
    },
    {
      "code": "S0001007",
      "name": "Phổ thông TH School",
      "provinceCode": "0001"
    },
    {
      "code": "S0001008",
      "name": "PT Võ Thuật Bảo Long",
      "provinceCode": "0001"
    },
    {
      "code": "S0001009",
      "name": "PTDL Hermann Gmeiner",
      "provinceCode": "0001"
    },
    {
      "code": "S0001010",
      "name": "TH, THCS & THPT Chu Văn An",
      "provinceCode": "0001"
    },
    {
      "code": "S0001011",
      "name": "TH, THCS & THPT Korea Global School",
      "provinceCode": "0001"
    },
    {
      "code": "S0001012",
      "name": "TH, THCS & THPT Vinschool The Harmony",
      "provinceCode": "0001"
    },
    {
      "code": "S0001013",
      "name": "TH, THCS và THPT Khương Hạ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001014",
      "name": "TH, THCS và THPT Quốc tế Nhật Bản",
      "provinceCode": "0001"
    },
    {
      "code": "S0001015",
      "name": "TH, THCS, THPT song ngữ quốc tế Horizon tại TP Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001016",
      "name": "THCS & THPT Alfred Nobel",
      "provinceCode": "0001"
    },
    {
      "code": "S0001017",
      "name": "THCS & THPT Hồng Hà",
      "provinceCode": "0001"
    },
    {
      "code": "S0001018",
      "name": "THCS & THPT M.V. Lô-mô-nô-xốp",
      "provinceCode": "0001"
    },
    {
      "code": "S0001019",
      "name": "THCS & THPT Marie Curie",
      "provinceCode": "0001"
    },
    {
      "code": "S0001020",
      "name": "THCS & THPT Marie Curie - Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001021",
      "name": "THCS & THPT Phenikaa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001022",
      "name": "THCS & THPT Quốc tế Thăng Long",
      "provinceCode": "0001"
    },
    {
      "code": "S0001023",
      "name": "THCS & THPT Việt Úc Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001024",
      "name": "THCS - THPT Hoàng Diệu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001025",
      "name": "THCS - THPT Marie Curie - Long Biên",
      "provinceCode": "0001"
    },
    {
      "code": "S0001026",
      "name": "THCS và THPT Dewey Cầu Giấy",
      "provinceCode": "0001"
    },
    {
      "code": "S0001027",
      "name": "THCS và THPT Dwight Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001028",
      "name": "THCS và THPT Lương Thế Vinh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001029",
      "name": "THCS và THPT Nguyễn Bỉnh Khiêm - Cầu Giấy",
      "provinceCode": "0001"
    },
    {
      "code": "S0001030",
      "name": "THCS và THPT Nguyễn Siêu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001031",
      "name": "THCS và THPT Tạ Quang Bửu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001032",
      "name": "THCS-THPT Lê Quý Đôn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001033",
      "name": "THCS-THPT Nguyễn Tất Thành",
      "provinceCode": "0001"
    },
    {
      "code": "S0001034",
      "name": "THCS-THPT Quốc tế Singapore tại thành phố Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001035",
      "name": "THCS-THPT THSchool Hòa Lạc",
      "provinceCode": "0001"
    },
    {
      "code": "S0001036",
      "name": "THCS-THPT Trần Quốc Tuấn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001037",
      "name": "THPT An Dương Vương",
      "provinceCode": "0001"
    },
    {
      "code": "S0001038",
      "name": "THPT Ba Vì",
      "provinceCode": "0001"
    },
    {
      "code": "S0001039",
      "name": "THPT Bắc Đuống",
      "provinceCode": "0001"
    },
    {
      "code": "S0001040",
      "name": "THPT Bắc Hà - Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001041",
      "name": "THPT Bắc Lương Sơn - Thạch Thất",
      "provinceCode": "0001"
    },
    {
      "code": "S0001042",
      "name": "THPT Bắc Thăng Long",
      "provinceCode": "0001"
    },
    {
      "code": "S0001043",
      "name": "THPT Ban Mai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001044",
      "name": "THPT Bất Bạt",
      "provinceCode": "0001"
    },
    {
      "code": "S0001045",
      "name": "THPT Bình Minh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001046",
      "name": "THPT Cao Bá Quát - Gia Lâm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001047",
      "name": "THPT Cao Bá Quát-Quốc Oai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001048",
      "name": "THPT Cầu Giấy",
      "provinceCode": "0001"
    },
    {
      "code": "S0001049",
      "name": "THPT Chúc Động",
      "provinceCode": "0001"
    },
    {
      "code": "S0001050",
      "name": "THPT Chương Mỹ A",
      "provinceCode": "0001"
    },
    {
      "code": "S0001051",
      "name": "THPT Chương Mỹ B",
      "provinceCode": "0001"
    },
    {
      "code": "S0001052",
      "name": "THPT Chuyên Chu Văn An",
      "provinceCode": "0001"
    },
    {
      "code": "S0001053",
      "name": "THPT Chuyên Hà Nội - Amsterdam",
      "provinceCode": "0001"
    },
    {
      "code": "S0001054",
      "name": "THPT Chuyên Nguyễn Huệ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001055",
      "name": "THPT Chuyên Sơn Tây",
      "provinceCode": "0001"
    },
    {
      "code": "S0001056",
      "name": "THPT Cổ Loa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001057",
      "name": "THPT Đa Phúc",
      "provinceCode": "0001"
    },
    {
      "code": "S0001058",
      "name": "THPT Đại Cường",
      "provinceCode": "0001"
    },
    {
      "code": "S0001059",
      "name": "THPT Đại Mỗ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001060",
      "name": "THPT Đan Phượng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001061",
      "name": "THPT Đặng Thai Mai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001062",
      "name": "THPT Đặng Tiến Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001063",
      "name": "THPT Đào Duy Từ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001064",
      "name": "THPT Đinh Tiên Hoàng - Ba Đình",
      "provinceCode": "0001"
    },
    {
      "code": "S0001065",
      "name": "THPT Đoàn Kết - Hai Bà Trưng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001066",
      "name": "THPT Đoàn Thị Điểm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001067",
      "name": "THPT Đông Anh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001068",
      "name": "THPT Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001069",
      "name": "THPT Đông Đô",
      "provinceCode": "0001"
    },
    {
      "code": "S0001070",
      "name": "THPT Đông Kinh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001071",
      "name": "THPT Đông Mỹ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001072",
      "name": "THPT Đồng Quan",
      "provinceCode": "0001"
    },
    {
      "code": "S0001073",
      "name": "THPT Dương Xá",
      "provinceCode": "0001"
    },
    {
      "code": "S0001074",
      "name": "THPT EINSTEIN",
      "provinceCode": "0001"
    },
    {
      "code": "S0001075",
      "name": "THPT FPT",
      "provinceCode": "0001"
    },
    {
      "code": "S0001076",
      "name": "THPT Green City Academy",
      "provinceCode": "0001"
    },
    {
      "code": "S0001077",
      "name": "THPT Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001078",
      "name": "THPT Hai Bà Trưng - Thạch Thất",
      "provinceCode": "0001"
    },
    {
      "code": "S0001079",
      "name": "THPT Hồ Tùng Mậu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001080",
      "name": "THPT Hoài Đức A",
      "provinceCode": "0001"
    },
    {
      "code": "S0001081",
      "name": "THPT Hoài Đức B",
      "provinceCode": "0001"
    },
    {
      "code": "S0001082",
      "name": "THPT Hoài Đức C",
      "provinceCode": "0001"
    },
    {
      "code": "S0001083",
      "name": "THPT Hoàng Cầu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001084",
      "name": "THPT Hoàng Long",
      "provinceCode": "0001"
    },
    {
      "code": "S0001085",
      "name": "THPT Hoàng Mai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001086",
      "name": "THPT Hoàng Văn Thụ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001087",
      "name": "THPT Hồng Đức",
      "provinceCode": "0001"
    },
    {
      "code": "S0001088",
      "name": "THPT Hồng Thái",
      "provinceCode": "0001"
    },
    {
      "code": "S0001089",
      "name": "THPT Hợp Thanh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001090",
      "name": "THPT Huỳnh Thúc Kháng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001091",
      "name": "THPT Khoa học Giáo dục",
      "provinceCode": "0001"
    },
    {
      "code": "S0001092",
      "name": "THPT Khương Đình",
      "provinceCode": "0001"
    },
    {
      "code": "S0001093",
      "name": "THPT Kim Anh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001094",
      "name": "THPT Kim Liên",
      "provinceCode": "0001"
    },
    {
      "code": "S0001095",
      "name": "THPT Kinh Đô",
      "provinceCode": "0001"
    },
    {
      "code": "S0001096",
      "name": "THPT Lạc Long Quân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001097",
      "name": "THPT Lam Hồng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001098",
      "name": "THPT Lâm Nghiệp",
      "provinceCode": "0001"
    },
    {
      "code": "S0001099",
      "name": "THPT Lê Hồng Phong",
      "provinceCode": "0001"
    },
    {
      "code": "S0001100",
      "name": "THPT Lê Lợi",
      "provinceCode": "0001"
    },
    {
      "code": "S0001101",
      "name": "THPT Lê Ngọc Hân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001102",
      "name": "THPT Lê Quý Đôn - Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001103",
      "name": "THPT Lê Quý Đôn - Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001104",
      "name": "THPT Lê Thánh Tông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001105",
      "name": "THPT Lê Văn Thiêm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001106",
      "name": "THPT Liên Hà",
      "provinceCode": "0001"
    },
    {
      "code": "S0001107",
      "name": "THPT Lômônôxốp Tây Hà Nội",
      "provinceCode": "0001"
    },
    {
      "code": "S0001108",
      "name": "THPT Lương Thế Vinh - Ba Vì",
      "provinceCode": "0001"
    },
    {
      "code": "S0001109",
      "name": "THPT Lương Văn Can",
      "provinceCode": "0001"
    },
    {
      "code": "S0001110",
      "name": "THPT Lưu Hoàng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001111",
      "name": "THPT Lý Thái Tổ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001112",
      "name": "THPT Lý Thánh Tông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001113",
      "name": "THPT Lý Thường Kiệt",
      "provinceCode": "0001"
    },
    {
      "code": "S0001114",
      "name": "THPT Lý Tử Tấn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001115",
      "name": "THPT Mạc Đĩnh Chi",
      "provinceCode": "0001"
    },
    {
      "code": "S0001116",
      "name": "THPT Mai Hắc Đế",
      "provinceCode": "0001"
    },
    {
      "code": "S0001117",
      "name": "THPT May",
      "provinceCode": "0001"
    },
    {
      "code": "S0001118",
      "name": "THPT Mê Linh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001119",
      "name": "THPT Minh Hà",
      "provinceCode": "0001"
    },
    {
      "code": "S0001120",
      "name": "THPT Minh Khai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001121",
      "name": "THPT Minh Phú",
      "provinceCode": "0001"
    },
    {
      "code": "S0001122",
      "name": "THPT Minh Quang",
      "provinceCode": "0001"
    },
    {
      "code": "S0001123",
      "name": "THPT Minh Trí",
      "provinceCode": "0001"
    },
    {
      "code": "S0001124",
      "name": "THPT Mỹ Đình",
      "provinceCode": "0001"
    },
    {
      "code": "S0001125",
      "name": "THPT Mỹ Đức A",
      "provinceCode": "0001"
    },
    {
      "code": "S0001126",
      "name": "THPT Mỹ Đức B",
      "provinceCode": "0001"
    },
    {
      "code": "S0001127",
      "name": "THPT Mỹ Đức C",
      "provinceCode": "0001"
    },
    {
      "code": "S0001128",
      "name": "THPT Ngô Gia Tự - Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001129",
      "name": "THPT Ngô Quyền - Ba Vì",
      "provinceCode": "0001"
    },
    {
      "code": "S0001130",
      "name": "THPT Ngô Quyền - Đông Anh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001131",
      "name": "THPT Ngô Sỹ Liên",
      "provinceCode": "0001"
    },
    {
      "code": "S0001132",
      "name": "THPT Ngô Thì Nhậm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001133",
      "name": "THPT Ngọc Hồi",
      "provinceCode": "0001"
    },
    {
      "code": "S0001134",
      "name": "THPT Ngọc Tảo",
      "provinceCode": "0001"
    },
    {
      "code": "S0001135",
      "name": "THPT Nguyễn Bỉnh Khiêm - Phú Xuyên",
      "provinceCode": "0001"
    },
    {
      "code": "S0001136",
      "name": "THPT Nguyễn Đình Chiểu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001137",
      "name": "THPT Nguyễn Du - Thanh Oai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001138",
      "name": "THPT Nguyễn Gia Thiều",
      "provinceCode": "0001"
    },
    {
      "code": "S0001139",
      "name": "THPT Nguyễn Huệ - Bắc Từ Liêm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001140",
      "name": "THPT Nguyễn Quốc Trinh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001141",
      "name": "THPT Nguyễn Tất Thành",
      "provinceCode": "0001"
    },
    {
      "code": "S0001142",
      "name": "THPT Nguyễn Thị Minh Khai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001143",
      "name": "THPT Nguyễn Thượng Hiền - Ứng Hòa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001144",
      "name": "THPT Nguyễn Trãi - Ba Đình",
      "provinceCode": "0001"
    },
    {
      "code": "S0001145",
      "name": "THPT Nguyễn Trãi-Thường Tín",
      "provinceCode": "0001"
    },
    {
      "code": "S0001146",
      "name": "THPT Nguyễn Văn Cừ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001147",
      "name": "THPT Nguyễn Văn Huyên",
      "provinceCode": "0001"
    },
    {
      "code": "S0001148",
      "name": "THPT Nguyễn Văn Trỗi",
      "provinceCode": "0001"
    },
    {
      "code": "S0001149",
      "name": "THPT Nhân Chính",
      "provinceCode": "0001"
    },
    {
      "code": "S0001150",
      "name": "THPT Olympia",
      "provinceCode": "0001"
    },
    {
      "code": "S0001151",
      "name": "THPT Phạm Hồng Thái",
      "provinceCode": "0001"
    },
    {
      "code": "S0001152",
      "name": "THPT Phạm Ngũ Lão",
      "provinceCode": "0001"
    },
    {
      "code": "S0001153",
      "name": "THPT Phạm Văn Đồng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001154",
      "name": "THPT Phan Bội Châu",
      "provinceCode": "0001"
    },
    {
      "code": "S0001155",
      "name": "THPT Phan Chu Trinh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001156",
      "name": "THPT Phan Đình Phùng",
      "provinceCode": "0001"
    },
    {
      "code": "S0001157",
      "name": "THPT Phan Huy Chú - Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001158",
      "name": "THPT Phan Huy Chú - Thạch Thất",
      "provinceCode": "0001"
    },
    {
      "code": "S0001159",
      "name": "THPT Phan Huy Chú Quốc Oai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001160",
      "name": "THPT Phú Xuyên A",
      "provinceCode": "0001"
    },
    {
      "code": "S0001161",
      "name": "THPT Phú Xuyên B",
      "provinceCode": "0001"
    },
    {
      "code": "S0001162",
      "name": "THPT Phúc Lợi",
      "provinceCode": "0001"
    },
    {
      "code": "S0001163",
      "name": "THPT Phúc Thọ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001164",
      "name": "THPT Phùng Khắc Khoan - Thạch Thất",
      "provinceCode": "0001"
    },
    {
      "code": "S0001165",
      "name": "THPT Phùng Khắc Khoan- Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001166",
      "name": "THPT Quang Minh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001167",
      "name": "THPT Quảng Oai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001168",
      "name": "THPT Quang Trung - Đống Đa",
      "provinceCode": "0001"
    },
    {
      "code": "S0001169",
      "name": "THPT Quang Trung - Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001170",
      "name": "THPT Quốc Oai",
      "provinceCode": "0001"
    },
    {
      "code": "S0001171",
      "name": "THPT Sóc Sơn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001172",
      "name": "THPT Tân Dân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001173",
      "name": "THPT Tân Lập",
      "provinceCode": "0001"
    },
    {
      "code": "S0001174",
      "name": "THPT Tây Đô",
      "provinceCode": "0001"
    },
    {
      "code": "S0001175",
      "name": "THPT Tây Hồ",
      "provinceCode": "0001"
    },
    {
      "code": "S0001176",
      "name": "THPT Tây Sơn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001177",
      "name": "THPT Thạch Bàn",
      "provinceCode": "0001"
    },
    {
      "code": "S0001178",
      "name": "THPT Thạch Thất",
      "provinceCode": "0001"
    },
    {
      "code": "S0001179",
      "name": "THPT Thăng Long",
      "provinceCode": "0001"
    },
    {
      "code": "S0001180",
      "name": "THPT Thanh Oai A",
      "provinceCode": "0001"
    },
    {
      "code": "S0001181",
      "name": "THPT Thanh Oai B",
      "provinceCode": "0001"
    },
    {
      "code": "S0001182",
      "name": "THPT Thanh Xuân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001183",
      "name": "THPT Thọ Xuân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001184",
      "name": "THPT Thượng Cát",
      "provinceCode": "0001"
    },
    {
      "code": "S0001185",
      "name": "THPT Thường Tín",
      "provinceCode": "0001"
    },
    {
      "code": "S0001186",
      "name": "THPT Tiền Phong",
      "provinceCode": "0001"
    },
    {
      "code": "S0001187",
      "name": "THPT Tiến Thịnh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001188",
      "name": "THPT Tô Hiến Thành",
      "provinceCode": "0001"
    },
    {
      "code": "S0001189",
      "name": "THPT Tô Hiệu - Gia Lâm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001190",
      "name": "THPT Tô Hiệu - Thường Tín",
      "provinceCode": "0001"
    },
    {
      "code": "S0001191",
      "name": "THPT Trần Đăng Ninh",
      "provinceCode": "0001"
    },
    {
      "code": "S0001192",
      "name": "THPT Trần Hưng Đạo - Hà Đông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001193",
      "name": "THPT Trần Hưng Đạo - Thanh Xuân",
      "provinceCode": "0001"
    },
    {
      "code": "S0001194",
      "name": "THPT Trần Nhân Tông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001195",
      "name": "THPT Trần Phú - Ba Vì",
      "provinceCode": "0001"
    },
    {
      "code": "S0001196",
      "name": "THPT Trần Phú - Hoàn Kiếm",
      "provinceCode": "0001"
    },
    {
      "code": "S0001197",
      "name": "THPT Trần Quang Khải",
      "provinceCode": "0001"
    },
    {
      "code": "S0001198",
      "name": "THPT Trần Thánh Tông",
      "provinceCode": "0001"
    },
    {
      "code": "S0001199",
      "name": "THPT Trí Đức",
      "provinceCode": "0001"
    },
    {
      "code": "S0001200",
      "name": "THPT Trung Giã - Sóc Sơn",
      "provinceCode": "0001"
    }
  ]
}
```

### 11. `GET /v1/auth/waiting-room/ticket` — `HTTP 404`

- **Full URL**: `https://api.hsa.edu.vn/v1/auth/waiting-room/ticket`
- **HTTP Status**: `404`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `11.0 ms` | **Size**: `251 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/not-found",
  "title": "Không tìm thấy dữ liệu",
  "status": 404,
  "detail": "Không tìm thấy vé chờ.",
  "instance": "/v1/auth/waiting-room/ticket",
  "code": "NOT_FOUND",
  "traceId": "53d7e19fe47e5269f4bf0486dbf4c3f3"
}
```

### 12. `GET /v1/directory/provinces/0001/wards` — `Public OK`

- **Full URL**: `https://api.hsa.edu.vn/v1/directory/provinces/0001/wards`
- **HTTP Status**: `200`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `Oo` | **Latency**: `40.8 ms` | **Size**: `10416 bytes`
- **Cache-Control**: `public, max-age=0, s-maxage=3600`

```json
{
  "provinceCode": "0001",
  "provinceName": "Hà Nội",
  "items": [
    {
      "code": "0002",
      "name": "An Khánh",
      "kind": "XA",
      "fullName": "xã An Khánh"
    },
    {
      "code": "0003",
      "name": "Ba Đình",
      "kind": "PHUONG",
      "fullName": "phường Ba Đình"
    },
    {
      "code": "0004",
      "name": "Ba Vì",
      "kind": "XA",
      "fullName": "xã Ba Vì"
    },
    {
      "code": "0005",
      "name": "Bạch Mai",
      "kind": "PHUONG",
      "fullName": "phường Bạch Mai"
    },
    {
      "code": "0006",
      "name": "Bất Bạt",
      "kind": "XA",
      "fullName": "xã Bất Bạt"
    },
    {
      "code": "0007",
      "name": "Bát Tràng",
      "kind": "XA",
      "fullName": "xã Bát Tràng"
    },
    {
      "code": "0008",
      "name": "Bình Minh",
      "kind": "XA",
      "fullName": "xã Bình Minh"
    },
    {
      "code": "0009",
      "name": "Bồ Đề",
      "kind": "PHUONG",
      "fullName": "phường Bồ Đề"
    },
    {
      "code": "0010",
      "name": "Cầu Giấy",
      "kind": "PHUONG",
      "fullName": "phường Cầu Giấy"
    },
    {
      "code": "0011",
      "name": "Chương Dương",
      "kind": "XA",
      "fullName": "xã Chương Dương"
    },
    {
      "code": "0012",
      "name": "Chương Mỹ",
      "kind": "PHUONG",
      "fullName": "phường Chương Mỹ"
    },
    {
      "code": "0013",
      "name": "Chuyên Mỹ",
      "kind": "XA",
      "fullName": "xã Chuyên Mỹ"
    },
    {
      "code": "0014",
      "name": "Cổ Đô",
      "kind": "XA",
      "fullName": "xã Cổ Đô"
    },
    {
      "code": "0015",
      "name": "Cửa Nam",
      "kind": "PHUONG",
      "fullName": "phường Cửa Nam"
    },
    {
      "code": "0016",
      "name": "Đa Phúc",
      "kind": "XA",
      "fullName": "xã Đa Phúc"
    },
    {
      "code": "0017",
      "name": "Đại Mỗ",
      "kind": "PHUONG",
      "fullName": "phường Đại Mỗ"
    },
    {
      "code": "0018",
      "name": "Đại Thanh",
      "kind": "XA",
      "fullName": "xã Đại Thanh"
    },
    {
      "code": "0019",
      "name": "Đại Xuyên",
      "kind": "XA",
      "fullName": "xã Đại Xuyên"
    },
    {
      "code": "0020",
      "name": "Dân Hòa",
      "kind": "XA",
      "fullName": "xã Dân Hòa"
    },
    {
      "code": "0021",
      "name": "Đan Phượng",
      "kind": "XA",
      "fullName": "xã Đan Phượng"
    },
    {
      "code": "0022",
      "name": "Định Công",
      "kind": "PHUONG",
      "fullName": "phường Định Công"
    },
    {
      "code": "0023",
      "name": "Đoài Phương",
      "kind": "XA",
      "fullName": "xã Đoài Phương"
    },
    {
      "code": "0024",
      "name": "Đông Anh",
      "kind": "XA",
      "fullName": "xã Đông Anh"
    },
    {
      "code": "0025",
      "name": "Đống Đa",
      "kind": "PHUONG",
      "fullName": "phường Đống Đa"
    },
    {
      "code": "0026",
      "name": "Đông Ngạc",
      "kind": "PHUONG",
      "fullName": "phường Đông Ngạc"
    },
    {
      "code": "0027",
      "name": "Dương Hòa",
      "kind": "XA",
      "fullName": "xã Dương Hòa"
    },
    {
      "code": "0028",
      "name": "Dương Nội",
      "kind": "PHUONG",
      "fullName": "phường Dương Nội"
    },
    {
      "code": "0029",
      "name": "Gia Lâm",
      "kind": "XA",
      "fullName": "xã Gia Lâm"
    },
    {
      "code": "0030",
      "name": "Giảng Võ",
      "kind": "PHUONG",
      "fullName": "phường Giảng Võ"
    },
    {
      "code": "0031",
      "name": "Hạ Bằng",
      "kind": "XA",
      "fullName": "xã Hạ Bằng"
    },
    {
      "code": "0032",
      "name": "Hà Đông",
      "kind": "PHUONG",
      "fullName": "phường Hà Đông"
    },
    {
      "code": "0033",
      "name": "Hai Bà Trưng",
      "kind": "PHUONG",
      "fullName": "phường Hai Bà Trưng"
    },
    {
      "code": "0034",
      "name": "Hát Môn",
      "kind": "XA",
      "fullName": "xã Hát Môn"
    },
    {
      "code": "0035",
      "name": "Hòa Lạc",
      "kind": "XA",
      "fullName": "xã Hòa Lạc"
    },
    {
      "code": "0036",
      "name": "Hòa Phú",
      "kind": "XA",
      "fullName": "xã Hòa Phú"
    },
    {
      "code": "0037",
      "name": "Hòa Xá",
      "kind": "XA",
      "fullName": "xã Hòa Xá"
    },
    {
      "code": "0038",
      "name": "Hoài Đức",
      "kind": "XA",
      "fullName": "xã Hoài Đức"
    },
    {
      "code": "0039",
      "name": "Hoàn Kiếm",
      "kind": "PHUONG",
      "fullName": "phường Hoàn Kiếm"
    },
    {
      "code": "0040",
      "name": "Hoàng Liệt",
      "kind": "PHUONG",
      "fullName": "phường Hoàng Liệt"
    },
    {
      "code": "0041",
      "name": "Hoàng Mai",
      "kind": "PHUONG",
      "fullName": "phường Hoàng Mai"
    },
    {
      "code": "0042",
      "name": "Hồng Hà",
      "kind": "PHUONG",
      "fullName": "phường Hồng Hà"
    },
    {
      "code": "0043",
      "name": "Hồng Sơn",
      "kind": "XA",
      "fullName": "xã Hồng Sơn"
    },
    {
      "code": "0044",
      "name": "Hồng Vân",
      "kind": "XA",
      "fullName": "xã Hồng Vân"
    },
    {
      "code": "0045",
      "name": "Hưng Đạo",
      "kind": "XA",
      "fullName": "xã Hưng Đạo"
    },
    {
      "code": "0046",
      "name": "Hương Sơn",
      "kind": "XA",
      "fullName": "xã Hương Sơn"
    },
    {
      "code": "0047",
      "name": "Khương Đình",
      "kind": "PHUONG",
      "fullName": "phường Khương Đình"
    },
    {
      "code": "0048",
      "name": "Kiến Hưng",
      "kind": "PHUONG",
      "fullName": "phường Kiến Hưng"
    },
    {
      "code": "0049",
      "name": "Kiều Phú",
      "kind": "XA",
      "fullName": "xã Kiều Phú"
    },
    {
      "code": "0050",
      "name": "Kim Anh",
      "kind": "XA",
      "fullName": "xã Kim Anh"
    },
    {
      "code": "0051",
      "name": "Kim Liên",
      "kind": "PHUONG",
      "fullName": "phường Kim Liên"
    },
    {
      "code": "0052",
      "name": "Láng",
      "kind": "PHUONG",
      "fullName": "phường Láng"
    },
    {
      "code": "0053",
      "name": "Liên Minh",
      "kind": "XA",
      "fullName": "xã Liên Minh"
    },
    {
      "code": "0054",
      "name": "Lĩnh Nam",
      "kind": "PHUONG",
      "fullName": "phường Lĩnh Nam"
    },
    {
      "code": "0055",
      "name": "Long Biên",
      "kind": "PHUONG",
      "fullName": "phường Long Biên"
    },
    {
      "code": "0056",
      "name": "Mê Linh",
      "kind": "XA",
      "fullName": "xã Mê Linh"
    },
    {
      "code": "0057",
      "name": "Minh Châu",
      "kind": "XA",
      "fullName": "xã Minh Châu"
    },
    {
      "code": "0058",
      "name": "Mỹ Đức",
      "kind": "XA",
      "fullName": "xã Mỹ Đức"
    },
    {
      "code": "0059",
      "name": "Nam Phù",
      "kind": "XA",
      "fullName": "xã Nam Phù"
    },
    {
      "code": "0060",
      "name": "Nghĩa Đô",
      "kind": "PHUONG",
      "fullName": "phường Nghĩa Đô"
    },
    {
      "code": "0061",
      "name": "Ngọc Hà",
      "kind": "PHUONG",
      "fullName": "phường Ngọc Hà"
    },
    {
      "code": "0062",
      "name": "Ngọc Hồi",
      "kind": "XA",
      "fullName": "xã Ngọc Hồi"
    },
    {
      "code": "0063",
      "name": "Nội Bài",
      "kind": "XA",
      "fullName": "xã Nội Bài"
    },
    {
      "code": "0064",
      "name": "Ô Chợ Dừa",
      "kind": "PHUONG",
      "fullName": "phường Ô Chợ Dừa"
    },
    {
      "code": "0065",
      "name": "Ô Diên",
      "kind": "XA",
      "fullName": "xã Ô Diên"
    },
    {
      "code": "0066",
      "name": "Phú Cát",
      "kind": "XA",
      "fullName": "xã Phú Cát"
    },
    {
      "code": "0067",
      "name": "Phú Diễn",
      "kind": "PHUONG",
      "fullName": "phường Phú Diễn"
    },
    {
      "code": "0068",
      "name": "Phù Đổng",
      "kind": "XA",
      "fullName": "xã Phù Đổng"
    },
    {
      "code": "0069",
      "name": "Phú Lương",
      "kind": "PHUONG",
      "fullName": "phường Phú Lương"
    },
    {
      "code": "0070",
      "name": "Phú Nghĩa",
      "kind": "XA",
      "fullName": "xã Phú Nghĩa"
    },
    {
      "code": "0071",
      "name": "Phú Thượng",
      "kind": "PHUONG",
      "fullName": "phường Phú Thượng"
    },
    {
      "code": "0072",
      "name": "Phú Xuyên",
      "kind": "XA",
      "fullName": "xã Phú Xuyên"
    },
    {
      "code": "0073",
      "name": "Phúc Lộc",
      "kind": "XA",
      "fullName": "xã Phúc Lộc"
    },
    {
      "code": "0074",
      "name": "Phúc Lợi",
      "kind": "PHUONG",
      "fullName": "phường Phúc Lợi"
    },
    {
      "code": "0075",
      "name": "Phúc Sơn",
      "kind": "XA",
      "fullName": "xã Phúc Sơn"
    },
    {
      "code": "0076",
      "name": "Phúc Thịnh",
      "kind": "XA",
      "fullName": "xã Phúc Thịnh"
    },
    {
      "code": "0077",
      "name": "Phúc Thọ",
      "kind": "XA",
      "fullName": "xã Phúc Thọ"
    },
    {
      "code": "0078",
      "name": "Phượng Dực",
      "kind": "XA",
      "fullName": "xã Phượng Dực"
    },
    {
      "code": "0079",
      "name": "Phương Liệt",
      "kind": "PHUONG",
      "fullName": "phường Phương Liệt"
    },
    {
      "code": "0080",
      "name": "Quảng Bị",
      "kind": "XA",
      "fullName": "xã Quảng Bị"
    },
    {
      "code": "0081",
      "name": "Quang Minh",
      "kind": "XA",
      "fullName": "xã Quang Minh"
    },
    {
      "code": "0082",
      "name": "Quảng Oai",
      "kind": "XA",
      "fullName": "xã Quảng Oai"
    },
    {
      "code": "0083",
      "name": "Quốc Oai",
      "kind": "XA",
      "fullName": "xã Quốc Oai"
    },
    {
      "code": "0084",
      "name": "Sóc Sơn",
      "kind": "XA",
      "fullName": "xã Sóc Sơn"
    },
    {
      "code": "0085",
      "name": "Sơn Đồng",
      "kind": "XA",
      "fullName": "xã Sơn Đồng"
    },
    {
      "code": "0086",
      "name": "Sơn Tây",
      "kind": "PHUONG",
      "fullName": "phường Sơn Tây"
    },
    {
      "code": "0087",
      "name": "Suối Hai",
      "kind": "XA",
      "fullName": "xã Suối Hai"
    },
    {
      "code": "0088",
      "name": "Tam Hưng",
      "kind": "XA",
      "fullName": "xã Tam Hưng"
    },
    {
      "code": "0089",
      "name": "Tây Hồ",
      "kind": "PHUONG",
      "fullName": "phường Tây Hồ"
    },
    {
      "code": "0090",
      "name": "Tây Mỗ",
      "kind": "PHUONG",
      "fullName": "phường Tây Mỗ"
    },
    {
      "code": "0091",
      "name": "Tây Phương",
      "kind": "XA",
      "fullName": "xã Tây Phương"
    },
    {
      "code": "0092",
      "name": "Tây Tựu",
      "kind": "PHUONG",
      "fullName": "phường Tây Tựu"
    },
    {
      "code": "0093",
      "name": "Thạch Thất",
      "kind": "XA",
      "fullName": "xã Thạch Thất"
    },
    {
      "code": "0094",
      "name": "Thanh Liệt",
      "kind": "PHUONG",
      "fullName": "phường Thanh Liệt"
    },
    {
      "code": "0095",
      "name": "Thanh Oai",
      "kind": "XA",
      "fullName": "xã Thanh Oai"
    },
    {
      "code": "0096",
      "name": "Thanh Trì",
      "kind": "XA",
      "fullName": "xã Thanh Trì"
    },
    {
      "code": "0097",
      "name": "Thanh Xuân",
      "kind": "PHUONG",
      "fullName": "phường Thanh Xuân"
    },
    {
      "code": "0098",
      "name": "Thiên Lộc",
      "kind": "XA",
      "fullName": "xã Thiên Lộc"
    },
    {
      "code": "0099",
      "name": "Thư Lâm",
      "kind": "XA",
      "fullName": "xã Thư Lâm"
    },
    {
      "code": "0100",
      "name": "Thuận An",
      "kind": "XA",
      "fullName": "xã Thuận An"
    },
    {
      "code": "0101",
      "name": "Thượng Cát",
      "kind": "PHUONG",
      "fullName": "phường Thượng Cát"
    },
    {
      "code": "0102",
      "name": "Thượng Phúc",
      "kind": "XA",
      "fullName": "xã Thượng Phúc"
    },
    {
      "code": "0103",
      "name": "Thường Tín",
      "kind": "XA",
      "fullName": "xã Thường Tín"
    },
    {
      "code": "0104",
      "name": "Tiến Thắng",
      "kind": "XA",
      "fullName": "xã Tiến Thắng"
    },
    {
      "code": "0105",
      "name": "Trần Phú",
      "kind": "XA",
      "fullName": "xã Trần Phú"
    },
    {
      "code": "0106",
      "name": "Trung Giã",
      "kind": "XA",
      "fullName": "xã Trung Giã"
    },
    {
      "code": "0107",
      "name": "Từ Liêm",
      "kind": "PHUONG",
      "fullName": "phường Từ Liêm"
    },
    {
      "code": "0108",
      "name": "Tùng Thiện",
      "kind": "PHUONG",
      "fullName": "phường Tùng Thiện"
    },
    {
      "code": "0109",
      "name": "Tương Mai",
      "kind": "PHUONG",
      "fullName": "phường Tương Mai"
    },
    {
      "code": "0110",
      "name": "Ứng Hòa",
      "kind": "XA",
      "fullName": "xã Ứng Hòa"
    },
    {
      "code": "0111",
      "name": "Ứng Thiên",
      "kind": "XA",
      "fullName": "xã Ứng Thiên"
    },
    {
      "code": "0112",
      "name": "Vân Đình",
      "kind": "XA",
      "fullName": "xã Vân Đình"
    },
    {
      "code": "0113",
      "name": "Văn Miếu - Quốc Tử Giám",
      "kind": "PHUONG",
      "fullName": "phường Văn Miếu - Quốc Tử Giám"
    },
    {
      "code": "0114",
      "name": "Vật Lại",
      "kind": "XA",
      "fullName": "xã Vật Lại"
    },
    {
      "code": "0115",
      "name": "Việt Hưng",
      "kind": "PHUONG",
      "fullName": "phường Việt Hưng"
    },
    {
      "code": "0116",
      "name": "Vĩnh Hưng",
      "kind": "PHUONG",
      "fullName": "phường Vĩnh Hưng"
    },
    {
      "code": "0117",
      "name": "Vĩnh Thanh",
      "kind": "XA",
      "fullName": "xã Vĩnh Thanh"
    },
    {
      "code": "0118",
      "name": "Vĩnh Tuy",
      "kind": "PHUONG",
      "fullName": "phường Vĩnh Tuy"
    },
    {
      "code": "0119",
      "name": "Xuân Đỉnh",
      "kind": "PHUONG",
      "fullName": "phường Xuân Đỉnh"
    },
    {
      "code": "0120",
      "name": "Xuân Mai",
      "kind": "XA",
      "fullName": "xã Xuân Mai"
    },
    {
      "code": "0121",
      "name": "Xuân Phương",
      "kind": "PHUONG",
      "fullName": "phường Xuân Phương"
    },
    {
      "code": "0122",
      "name": "Yên Bài",
      "kind": "XA",
      "fullName": "xã Yên Bài"
    },
    {
      "code": "0123",
      "name": "Yên Hòa",
      "kind": "PHUONG",
      "fullName": "phường Yên Hòa"
    },
    {
      "code": "0124",
      "name": "Yên Lãng",
      "kind": "XA",
      "fullName": "xã Yên Lãng"
    },
    {
      "code": "0125",
      "name": "Yên Nghĩa",
      "kind": "PHUONG",
      "fullName": "phường Yên Nghĩa"
    },
    {
      "code": "0126",
      "name": "Yên Sở",
      "kind": "PHUONG",
      "fullName": "phường Yên Sở"
    },
    {
      "code": "0127",
      "name": "Yên Xuân",
      "kind": "XA",
      "fullName": "xã Yên Xuân"
    }
  ]
}
```

### 13. `GET /v1/me/bootstrap` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/bootstrap`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `11.3 ms` | **Size**: `199 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/bootstrap",
  "code": "UNAUTHENTICATED",
  "traceId": "065606fc6bc5e03277893b6dfc8ff3b6"
}
```

### 14. `GET /v1/me/profile` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/profile`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `16.2 ms` | **Size**: `197 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/profile",
  "code": "UNAUTHENTICATED",
  "traceId": "e378ad9829cbad03b59d88c57c2ac7cd"
}
```

### 15. `GET /v1/me/profile/education` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/profile/education`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `14.0 ms` | **Size**: `207 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/profile/education",
  "code": "UNAUTHENTICATED",
  "traceId": "ce07b42ee247b7da51e81bf1c747dcf7"
}
```

### 16. `GET /v1/me/profile/aspirations` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/profile/aspirations`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `17.3 ms` | **Size**: `209 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/profile/aspirations",
  "code": "UNAUTHENTICATED",
  "traceId": "7f260030d00a469baa43f5dfd88c4c47"
}
```

### 17. `GET /v1/me/profile/transcript` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/profile/transcript`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `19.6 ms` | **Size**: `208 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/profile/transcript",
  "code": "UNAUTHENTICATED",
  "traceId": "53da230d9d72b9225d72bcb60c427fb4"
}
```

### 18. `GET /v1/me/documents` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/documents`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `12.6 ms` | **Size**: `199 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/documents",
  "code": "UNAUTHENTICATED",
  "traceId": "d885aa3552d63efa10e029a4f2cbab8a"
}
```

### 19. `GET /v1/me/inbox` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/me/inbox`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `20.0 ms` | **Size**: `195 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/me/inbox",
  "code": "UNAUTHENTICATED",
  "traceId": "a4cdbc8c04c35c7e6c388c9f00f362dc"
}
```

### 20. `GET /v1/exam/registrations/me` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/exam/registrations/me`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `13.8 ms` | **Size**: `208 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/exam/registrations/me",
  "code": "UNAUTHENTICATED",
  "traceId": "af0123aaf3a8846f483f6a01209fb660"
}
```

### 21. `GET /v1/exam/results/me` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/exam/results/me`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `20.9 ms` | **Size**: `202 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/exam/results/me",
  "code": "UNAUTHENTICATED",
  "traceId": "43bd57b4d49c1f797c2046eda2da892a"
}
```

### 22. `GET /v1/payment/methods` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/payment/methods`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `14.6 ms` | **Size**: `202 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/payment/methods",
  "code": "UNAUTHENTICATED",
  "traceId": "6340793d990ba3ac9c1a5b36370e9db9"
}
```

### 23. `GET /v1/payment/receipts/me` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/payment/receipts/me`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `15.5 ms` | **Size**: `206 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/payment/receipts/me",
  "code": "UNAUTHENTICATED",
  "traceId": "8efc3d33d62dcc259584dcd365905b77"
}
```

### 24. `GET /v1/invoice/invoices/me` — `Need login`

- **Full URL**: `https://api.hsa.edu.vn/v1/invoice/invoices/me`
- **HTTP Status**: `401`
- **Auth**: `Need login`
- **Frontend Client**: `sr` | **Latency**: `14.2 ms` | **Size**: `206 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/unauthenticated",
  "title": "Chưa đăng nhập",
  "status": 401,
  "instance": "/v1/invoice/invoices/me",
  "code": "UNAUTHENTICATED",
  "traceId": "198d9839dd2d0745b616386f4f829d3f"
}
```

### 25. `GET /exam/views/registration/available-period` — `HTTP 404`

- **Full URL**: `https://api.hsa.edu.vn/exam/views/registration/available-period`
- **HTTP Status**: `404`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `legacy` | **Latency**: `13.1 ms` | **Size**: `223 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/not-found",
  "title": "Không tìm thấy dữ liệu",
  "status": 404,
  "instance": "/exam/views/registration/available-period",
  "code": "NOT_FOUND",
  "traceId": "cd1d6225eb1cfc2bbeaca8287d1f90be"
}
```

### 26. `GET /exam/views/registration/available-batch` — `HTTP 404`

- **Full URL**: `https://api.hsa.edu.vn/exam/views/registration/available-batch`
- **HTTP Status**: `404`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `legacy` | **Latency**: `14.9 ms` | **Size**: `222 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/not-found",
  "title": "Không tìm thấy dữ liệu",
  "status": 404,
  "instance": "/exam/views/registration/available-batch",
  "code": "NOT_FOUND",
  "traceId": "2fb303c0d2756d3242ba9ff3ef936264"
}
```

### 27. `GET /exam/views/registration/available-location` — `HTTP 404`

- **Full URL**: `https://api.hsa.edu.vn/exam/views/registration/available-location`
- **HTTP Status**: `404`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `legacy` | **Latency**: `16.2 ms` | **Size**: `225 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/not-found",
  "title": "Không tìm thấy dữ liệu",
  "status": 404,
  "instance": "/exam/views/registration/available-location",
  "code": "NOT_FOUND",
  "traceId": "42586c8e4ace6b0542fe8057b690563f"
}
```

### 28. `GET /exam/views/registration/available-slot` — `HTTP 404`

- **Full URL**: `https://api.hsa.edu.vn/exam/views/registration/available-slot`
- **HTTP Status**: `404`
- **Auth**: `Public / No auth required`
- **Frontend Client**: `legacy` | **Latency**: `15.4 ms` | **Size**: `221 bytes`
- **Cache-Control**: `private, no-store`

```json
{
  "type": "https://api.hsa.edu.vn/errors/not-found",
  "title": "Không tìm thấy dữ liệu",
  "status": 404,
  "instance": "/exam/views/registration/available-slot",
  "code": "NOT_FOUND",
  "traceId": "649a08aff39a259e264263b7234f11f1"
}
```
