#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX 100

struct Patient {
    int no;
    char name[32];
    int age;
    struct Patient *next;
};

struct Patient *front = NULL;
struct Patient *rear = NULL;
int count = 0;
int nextNo = 1;

void enqueue(char name[], int age)
{
    struct Patient *p;

    if (count >= MAX) {
        printf("候診人數已滿\n");
        return;
    }

    p = (struct Patient *)malloc(sizeof(struct Patient));
    p->no = nextNo;
    nextNo++;
    strcpy(p->name, name);
    p->age = age;
    p->next = NULL;

    if (rear == NULL) {
        front = p;
        rear = p;
    } else {
        rear->next = p;
        rear = p;
    }
    count++;

    printf("掛號成功：%d 號 %s\n", p->no, p->name);
}

void dequeue()
{
    struct Patient *p;

    if (front == NULL) {
        printf("目前沒有候診病人\n");
        return;
    }

    p = front;
    front = front->next;
    if (front == NULL) {
        rear = NULL;
    }
    count--;

    printf("請 %d 號 %s 進診間\n", p->no, p->name);
    free(p);
}

void showList()
{
    struct Patient *p;

    if (front == NULL) {
        printf("目前沒有候診病人\n");
        return;
    }

    printf("號碼\t姓名\t年齡\n");
    p = front;
    while (p != NULL) {
        printf("%d\t%s\t%d\n", p->no, p->name, p->age);
        p = p->next;
    }
}

void showByAge()
{
    struct Patient *arr[MAX];
    struct Patient *p;
    struct Patient *temp;
    int n = 0;
    int i, j;

    if (front == NULL) {
        printf("目前沒有候診病人\n");
        return;
    }

    p = front;
    while (p != NULL) {
        arr[n] = p;
        n++;
        p = p->next;
    }

    for (i = 0; i < n - 1; i++) {
        for (j = 0; j < n - 1 - i; j++) {
            if (arr[j]->age < arr[j + 1]->age) {
                temp = arr[j];
                arr[j] = arr[j + 1];
                arr[j + 1] = temp;
            }
        }
    }

    printf("號碼\t姓名\t年齡\n");
    for (i = 0; i < n; i++) {
        printf("%d\t%s\t%d\n", arr[i]->no, arr[i]->name, arr[i]->age);
    }
}

int main()
{
    int choice;
    char name[32];
    int age;
    struct Patient *p;

    while (1) {
        printf("\n===== 簡易掛號候診系統 =====\n");
        printf("1. 掛號\n");
        printf("2. 叫號\n");
        printf("3. 候診名單\n");
        printf("4. 依年齡排序（長者優先）\n");
        printf("0. 離開\n");
        printf("請選擇：");

        if (scanf("%d", &choice) != 1) {
            break;
        }

        if (choice == 0) {
            break;
        } else if (choice == 1) {
            printf("姓名 年齡：");
            scanf("%31s %d", name, &age);
            if (age < 0) {
                printf("年齡輸入錯誤\n");
            } else {
                enqueue(name, age);
            }
        } else if (choice == 2) {
            dequeue();
        } else if (choice == 3) {
            showList();
        } else if (choice == 4) {
            showByAge();
        } else {
            printf("沒有這個選項\n");
        }
    }

    while (front != NULL) {
        p = front;
        front = front->next;
        free(p);
    }

    printf("系統結束\n");
    return 0;
}
